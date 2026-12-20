"""The orders after checkout: the account's history, one order's page with its journey, cancelling,
sending back, the receipt, and "Track an order" for guests.

An order is reached two ways:
- /profil/comenzi/<number>, for its account (RES-4831-7059): only the logged-in owner sees it;
- /comanda/<cod>, its own link, sent in every email about it: the code is a random UUID, so the
  link works like a key. That's how a guest comes back to their order, without an account.
Its buttons (cancel, send back, pay) work through the link's address, so they're the same for both.
"""
import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import emailuri, facturi, livrare, plati
from .comenzi import actualizeaza_rambursarea, anuleaza, anuleaza_neplatita, porneste_retur
from .cos import semn_comandat
from .forms import ReturForm, UrmarireForm
from .models import Order, OrderItem
from .views_cos import CHEIE_PLATA, s_a_comandat

RANDURI = Prefetch("items", queryset=OrderItem.objects.select_related("instrument__category"))


def _dupa_cod(cod):
    """The order with this link, or "not found" (also for a code that isn't even a UUID)."""
    try:
        return Order.objects.prefetch_related(RANDURI, "events").get(cod=cod)
    except (Order.DoesNotExist, ValidationError, ValueError):
        raise Http404("No order has this link.")


@login_required
def comenzi(request):
    """/profil/comenzi: the account's orders, newest first (Order's Meta.ordering). Not the holds
    of card payments still on Stripe's page: an order paid by card is placed once it's paid."""
    lista = list(request.user.orders.exclude(status=Order.Status.PLACED).prefetch_related(RANDURI))
    for comanda in lista:
        comanda.sosire = livrare.estimare(comanda)
    return render(request, "instruments/comenzi.html", {"comenzi": lista})


@login_required
def comanda(request, numar):
    """/profil/comenzi/<number>: one order. Only its owner sees it: anyone else gets "not found",
    which doesn't even confirm that the order exists."""
    gasita = get_object_or_404(Order.objects.prefetch_related(RANDURI, "events"), numar=numar.upper(), user=request.user)
    return _pagina(request, gasita)


def comanda_link(request, cod):
    """/comanda/<cod>: the same page, through the order's own link."""
    return _pagina(request, _dupa_cod(cod))


def _pagina(request, comanda):
    if not _la_zi(request, comanda):
        # a card payment that never came: the hold was let go, so there's no order to show
        messages.info(request, _("The payment didn't go through in time, so nothing was ordered and the instruments are back on sale."))
        return redirect("instruments:cos_virtual")
    if comanda.paid_at and request.session.get(CHEIE_PLATA) == str(comanda.cod):
        s_a_comandat(request)  # paid, but Stripe hadn't confirmed it yet when the customer came back
    context = {
        "comanda": comanda,
        "traseu": livrare.traseu(comanda),
        "repere": livrare.repere(comanda),
        "sosire": livrare.estimare(comanda),
        "viteza": settings.DELIVERY_SPEED,  # above 1: the deliveries are sped up, and the page says so
        "timp_plata": plati.TIMP_PLATA // 60,
        "cu_contul": request.user.is_authenticated and comanda.user_id == request.user.pk,
        "semn_comandat": semn_comandat(request),  # the first page after ordering: cos.js takes it out of the cart
    }
    # the order's page asks for its journey now and then while it moves (js/comanda-live.js)
    if request.GET.get("parte") == "urmarire":
        return render(request, "instruments/comanda_urmarire.html", context)
    return render(request, "instruments/comanda.html", context)


def _la_zi(request, comanda):
    """Before showing an order: its journey up to now, and its payment or refund as Stripe sees it.
    The background loop does the same; this way the page is right even when it isn't running.
    False if the order is gone: a hold whose card payment can't happen any more."""
    if comanda.asteapta_plata and plati.configurat():
        try:
            if plati.sincronizeaza(comanda) == "anulata":
                return False
        except stripe.StripeError:
            pass  # Stripe didn't answer: show the order as it is
    livrare.avanseaza(comanda)
    actualizeaza_rambursarea(comanda)
    comanda.refresh_from_db()
    return True


@require_POST
def anuleaza_comanda(request, cod):
    """"Cancel the order": before it's paid, or before it leaves the shop (then it's refunded)."""
    comanda = _dupa_cod(cod)
    if comanda.asteapta_plata:
        return _anuleaza_neplatita(request, comanda)
    if not comanda.se_poate_anula:
        messages.error(request, _("This order has left the shop, so it can't be cancelled now. Once it arrives, you can send it back."))
        return redirect(comanda)
    try:
        anulata = anuleaza(comanda)
    except stripe.StripeError:
        messages.error(request, _("The card payment service didn't answer, so the order wasn't cancelled. Try again in a minute."))
        return redirect(comanda)
    if anulata and comanda.status == Order.Status.REFUNDED:
        messages.success(request, _("Order %(numar)s is cancelled. %(suma)s are on their way back to your card.") % {
            "numar": comanda.numar, "suma": comanda.total_scris(),
        })
    elif anulata:
        messages.success(request, _("Order %(numar)s is cancelled, and its instruments are back on sale.") % {"numar": comanda.numar})
    return redirect(comanda)


def _anuleaza_neplatita(request, comanda):
    """Waiting for payment: first close Stripe's payment, so nobody can pay a cancelled order."""
    try:
        if comanda.stripe_session:
            plati.expira_sesiune(comanda.stripe_session)
    except stripe.InvalidRequestError:
        # Stripe refuses when it can't be closed: paid already, or closed already. Ask which.
        if plati.sincronizeaza(comanda) == "platita":
            messages.info(request, _("This order was paid in the meantime, so it wasn't cancelled."))
            return redirect(comanda)
    except stripe.StripeError:
        messages.error(request, _("The card payment service didn't answer, so the order wasn't cancelled. Try again in a minute."))
        return redirect(comanda)
    if anuleaza_neplatita(comanda):
        messages.success(request, _("Nothing was ordered or charged, and the instruments are back on sale."))
    return redirect("instruments:cos_virtual")


def anulare(request, cod):
    """/comanda/<cod>/anuleaza: the page that says what cancelling does, with its button."""
    comanda = _dupa_cod(cod)
    if not comanda.se_poate_anula:
        return redirect(comanda)
    return render(request, "instruments/rambursare.html", {"comanda": comanda})


def retur(request, cod):
    """/comanda/<cod>/retur: send a delivered order back. A courier collects it, and once it's back
    in the workshop the money goes back: to the card, or by bank transfer for cash."""
    comanda = _dupa_cod(cod)
    if not comanda.se_poate_returna:
        if comanda.status == Order.Status.DELIVERED:
            messages.info(request, _("The time to send this order back has passed. Call us if something's wrong with it."))
        return redirect(comanda)
    cu_iban = comanda.payment_method != Order.Payment.CARD
    form = ReturForm(request.POST or None, cu_iban=cu_iban)
    if request.method == "POST" and form.is_valid():
        if porneste_retur(comanda, form.text_motiv(), form.cleaned_data.get("iban", "")):
            messages.success(request, _("Your return has started. We've emailed you what happens next."))
        return redirect(comanda)
    return render(request, "instruments/retur.html", {"comanda": comanda, "form": form})


def chitanta(request, cod):
    """/comanda/<cod>/chitanta: the receipt, a page made for printing or saving as PDF."""
    comanda = _dupa_cod(cod)
    if comanda.paid_at is None:
        raise Http404("This order isn't paid yet.")
    return render(request, "instruments/chitanta.html", {"comanda": comanda, "acum": timezone.now()})


def factura(request, cod):
    """/comanda/<cod>/factura: the order's invoice (lab 10), as a PDF, made again from the order. The
    page of an order from the lab version links to it: a visitor without an account left no email to
    send the invoice to."""
    comanda = _dupa_cod(cod)
    if comanda.confirmed_at is None:
        raise Http404("This order isn't confirmed yet.")
    raspuns = HttpResponse(facturi.pdf_factura(comanda), content_type="application/pdf")
    raspuns["Content-Disposition"] = f'inline; filename="factura-{comanda.numar}.pdf"'
    return raspuns


def urmarire(request):
    """/urmarire: "Track an order", for guests. The order's number and email; if they match, the
    order's link goes to that email. The page says the same either way, so it can't be used to
    find out who ordered what."""
    form = UrmarireForm(request.POST or None, utilizator=request.user)
    if request.method == "POST" and form.is_valid():
        gasita = (Order.objects.exclude(status=Order.Status.PLACED)
                  .filter(numar=form.cleaned_data["numar"], email__iexact=form.cleaned_data["email"]).first())
        if gasita:
            emailuri.link_comanda(gasita)
        return render(request, "instruments/urmarire_trimis.html", {"email": form.cleaned_data["email"]})
    return render(request, "instruments/urmarire.html", {"form": form})
