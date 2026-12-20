"""The cart and checkout: /cos_virtual, "Buy" (the lab's "Cumpără"), and placing an order. What happens to an order
afterwards is in views_comenzi.py.

Lab 10: the cart is in the browser, in localStorage (static/js/cos.js), so adding, removing and
changing quantities never reach the server. The server is asked only for what it knows better:
the instruments' current prices and stock (/cos/date), and, at "Buy", it gets the cart itself
(/cos/cumpara). From there on, the order is made from the session's copy of it (cos.py): the
checkout, the address, the payment, the order and its invoice. The browser's cart keeps its
instruments all this time, and loses them only once the order is placed (s_a_comandat).

On the site's lab version (versiuni.py) there's no checkout: "Buy" places the order by itself, as lab
10 asks (_cumpara_pe_loc).

"Buy" is a POST with its CSRF token, like every change on the site.
"""
import json
import logging
from decimal import Decimal, InvalidOperation

import stripe
from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from . import plati, versiuni
from .comenzi import anuleaza_neplatita, confirma, renunta_la_comanda
from .cos import Cos, StocInsuficient, plaseaza_comanda, semn_comandat, total
from .forms import ComandaForm
from .models import Address, Instrument, Order, OrderItem

jurnal = logging.getLogger(__name__)

S_A_VANDUT = gettext_lazy("Someone bought some of these while you were ordering. Here's what's left.")
NU_RASPUNDE = gettext_lazy("The card payment service didn't answer, so the payment you started is still open. Try again in a minute.")


def date_produs(instrument, rezervate=0):
    """What the browser's cart keeps about an instrument (cos.js), as the server knows it now. The
    price is the database's, in lei: the script shows it in the page's currency."""
    return {
        "nume": instrument.name,
        "pret": str(instrument.price),
        "stoc": instrument.stock + rezervate,
        "url": instrument.get_absolute_url(),
        "imagine": instrument.image.url if instrument.image else "",
        "categorie": instrument.category.nume_local,
    }


def date_produse(request):
    """/cos/date?id=3&id=7: the instruments' current name, price and stock, as JSON. The cart page
    asks for them when it opens, so a price or stock that changed since they were added shows."""
    iduri = [int(i) for i in request.GET.getlist("id") if i.isdecimal()][:200]
    instrumente = Instrument.objects.filter(pk__in=iduri).select_related("category")
    # the ones held for this very browser's card payment, if it's still open, are in stock for it
    rezervate = dict(
        OrderItem.objects.filter(order__cod=request.session[CHEIE_PLATA], order__status=Order.Status.PLACED)
        .values_list("instrument_id", "quantity")
    ) if CHEIE_PLATA in request.session else {}
    return JsonResponse({"produse": {str(i.pk): date_produs(i, rezervate.get(i.pk, 0)) for i in instrumente}})


@require_POST
def cumpara(request):
    """/cos/cumpara, "Buy" on the cart page: the browser sends its whole cart, as JSON
    ({"produse": {"<id>": {"cantitate": 2, ...}}}). The server keeps only the ids and the quantities
    (the prices are its own, never the browser's), lowers what's past the stock, puts it in the
    session's cart and answers with the checkout's address, and a mark for what it took. The
    browser's cart doesn't change: it keeps the mark, for when the order is placed (cos.py).

    On the lab version, it answers with the address of the order, placed already."""
    try:
        corp = json.loads(request.body or b"{}")
        produse = corp["produse"]
        cerute = {int(id): int(rand["cantitate"] if isinstance(rand, dict) else rand) for id, rand in produse.items()}
    except (ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({"ok": False, "mesaj": _("The cart couldn't be read. Reload the page and try again.")}, status=400)
    try:
        platita = termina_plata(request)  # a card payment still open was for the cart as it was: it's settled first
    except stripe.StripeError:
        jurnal.warning("Couldn't settle a card payment with Stripe.", exc_info=True)
        return JsonResponse({"ok": False, "mesaj": NU_RASPUNDE}, status=503)
    if platita is not None:
        # paid in the meantime, so some of what was sent now is bought already: the cart page takes
        # it out, and the rest can be bought from there
        _platita_intre_timp(request, platita)
        return JsonResponse({"ok": True, "redirect": reverse("instruments:cos_virtual")})
    cos = Cos(request)
    cos.goleste()
    instrumente = {i.pk: i for i in Instrument.objects.filter(pk__in=cerute)}
    lipsuri = []
    for id, cerut in cerute.items():
        instrument = instrumente.get(id)
        if instrument is None or cerut < 1:
            continue
        if cos.seteaza(instrument, cerut) < cerut:
            if instrument.out_of_stock:
                lipsuri.append(_("%(instrument)s sold out meanwhile, so it isn't in this order.") % {"instrument": instrument.name})
            else:
                lipsuri.append(_("%(instrument)s: only %(numar)s left, so the order has that many.") % {
                    "instrument": instrument.name, "numar": instrument.stock,
                })
    if not cos.continut:
        return JsonResponse({
            "ok": False,
            "mesaj": _("None of these can be bought right now: they sold out or left the shop."),
            "produse": {str(i.pk): date_produs(i) for i in instrumente.values()},
        })
    # pe_loc: what the cart page said about "Buy" when it was pressed. A page from before the version
    # was changed (in another tab, or with Back) promised the checkout, so that's where it leads.
    if corp.get("pe_loc") and versiuni.laborator(request):
        return _cumpara_pe_loc(request, cos, _cum_l_a_aratat(cos, instrumente, produse))
    for lipsa in lipsuri:
        messages.warning(request, lipsa)
    return JsonResponse({"ok": True, "redirect": reverse("instruments:cos_comanda"), "semn": cos.marcheaza()})


def _cum_l_a_aratat(cos, instrumente, produse):
    """Is the cart still the one the page showed when "Buy" was pressed (produse, as the browser sent
    it): every instrument still here, as many of each, at the same price?"""
    try:
        return all(
            int(id) in instrumente and cos.cantitate(instrumente[int(id)]) == int(rand["cantitate"])
            and instrumente[int(id)].price == Decimal(str(rand["pret"]))
            for id, rand in produse.items()
        )
    except (KeyError, TypeError, InvalidOperation):
        return False  # without its price, for example: the cart page fills it in again


def _cumpara_pe_loc(request, cos, neschimbat):
    """Lab 10, task 3, the way it's written, on the site's lab version: "Buy" places the order, and
    that's all. Nothing is asked, so the order knows only what the site does: what was bought, and the
    account, if the visitor is logged in (its name and email are on the invoice, which is emailed to
    it). Where it goes and how it's paid stay open (Order.fara_detalii).

    Only the cart exactly as the page showed it is bought (neschimbat). If something was sold or got
    another price meanwhile, nothing is ordered, since there's no checkout to show it before: back to
    the cart page, which says what changed."""
    cont = request.user if request.user.is_authenticated else None
    semn = cos.marcheaza()
    try:
        if not neschimbat:
            raise StocInsuficient
        comanda = plaseaza_comanda(
            cos, email=cont.email if cont else "", nume=cont.get_full_name() if cont else "", telefon=cont.phone if cont else "",
            curier=False, plata=Order.Payment.UNSPECIFIED, utilizator=cont,
        )
    except StocInsuficient:
        messages.error(request, _("Nothing was ordered: something in your cart changed meanwhile. Look it over and press Buy again."))
        return JsonResponse({"ok": True, "redirect": reverse("instruments:cos_virtual")})
    s_a_comandat(request)
    confirma(comanda)  # its journey starts, and the invoice goes
    if cont:
        messages.success(request, _("Thank you! Order %(numar)s is placed. The invoice went to %(email)s.") % {
            "numar": comanda.numar, "email": comanda.email,
        })
    else:
        messages.success(request, _("Thank you! Order %(numar)s is placed.") % {"numar": comanda.numar})
    # the order's page has the mark, so the cart empties as it opens, and the marks on the cards go
    return JsonResponse({"ok": True, "redirect": comanda.get_absolute_url(), "semn": semn})


def _platita_intre_timp(request, comanda):
    messages.success(request, _("Order %(numar)s is paid. Thank you! Its instruments left your cart.") % {"numar": comanda.numar})


def cos_virtual(request):
    """/cos_virtual: the cart page. cos.js draws it from the browser's cart, with the prices and the
    stock it asks for (/cos/date), and says what changed. Coming back here from Stripe's page ends
    that payment (termina_plata), so what's in the cart can be changed."""
    try:
        platita = termina_plata(request)
    except stripe.StripeError:
        jurnal.warning("Couldn't settle a card payment with Stripe.", exc_info=True)
        messages.warning(request, NU_RASPUNDE)
    else:
        if platita is not None:
            _platita_intre_timp(request, platita)
    return render(request, "instruments/cos.html", {"semn_comandat": semn_comandat(request)})


# ---------- a card payment in progress ----------
# An order paid by card is placed only once it's paid. While the customer is on Stripe's page, the
# order exists only as a hold on its instruments (status "placed"), so nobody else buys them in
# the meantime; it isn't in "Your orders", and no email goes out about it. The session remembers
# it, and the checkout's choices, so that coming back to the site settles it:
# - paid: the cart is emptied, its instruments are in the order now;
# - not paid (Stripe's back link, the browser's Back, or any page of the cart): Stripe's page is
#   closed, so it can't be paid later, the hold is let go and the checkout opens with the same
#   choices, ready to change.

CHEIE_PLATA = "comanda_in_plata"   # the held order's code
CHEIE_ALEGERI = "alegeri_comanda"  # what the checkout form had, to fill it in again


def s_a_comandat(request):
    """The order is placed: for cash, when the button is pressed; for a card, once it's paid. Only
    now do its instruments leave the cart, the session's copy and the browser's (Cos.comandat)."""
    Cos(request).comandat()
    for cheie in (CHEIE_PLATA, CHEIE_ALEGERI):
        request.session.pop(cheie, None)


def termina_plata(request):
    """Settles this browser's card payment, if it has one. Returns the order if it turned out to
    be paid (its instruments leave the cart then), or None (no payment, or the hold let go).
    Raises stripe.StripeError if Stripe can't be asked: then nothing changes."""
    cod = request.session.get(CHEIE_PLATA)
    if not cod:
        return None
    comanda = Order.objects.filter(cod=cod).first()
    if comanda is not None and comanda.status == Order.Status.PLACED:
        try:
            if comanda.stripe_session:
                # closed first: once it's closed, nobody can pay a hold about to be let go
                plati.expira_sesiune(comanda.stripe_session)
        except stripe.InvalidRequestError:
            # Stripe refuses when it can't be closed: paid already, or closed already. Ask which.
            plati.sincronizeaza(comanda)
        anuleaza_neplatita(comanda)  # does nothing if it was paid in the meantime
        comanda = Order.objects.filter(cod=cod).first()
    del request.session[CHEIE_PLATA]
    if comanda is not None and comanda.paid_at:
        s_a_comandat(request)
        return comanda
    return None


def plaseaza(request):
    """/cos/comanda: checkout. Open to everyone, like on any shop: a guest types an email address
    and an address; an account picks its saved address and card.

    Sending the form doesn't place anything yet: a valid form comes back with a window showing
    the whole order (revizuire). Only its button, which sends the form again with confirmat=da,
    places it: at once for cash; for a card, saved or new, it leads to Stripe's page, and the order
    is placed once Stripe says it's paid."""
    if versiuni.laborator(request):
        return redirect("instruments:cos_virtual")  # no checkout there: "Buy", on the cart page, is enough
    try:
        platita = termina_plata(request)  # back from Stripe without paying, or here again meanwhile
    except stripe.StripeError:
        jurnal.warning("Couldn't settle a card payment with Stripe.", exc_info=True)
        messages.error(request, NU_RASPUNDE)
        return redirect("instruments:cos_virtual")
    if platita is not None:
        messages.success(request, _("Order %(numar)s is paid already. Thank you!") % {"numar": platita.numar})
        return redirect(platita)

    cos = Cos(request)
    randuri, schimbate = cos.randuri()
    if schimbate:
        # the visitor should see the new cart before ordering it; the cart page says what changed
        messages.error(request, S_A_VANDUT)
        return redirect("instruments:cos_virtual")
    if not randuri:
        # nothing was sent with "Buy", or it's ordered already
        messages.info(request, _("To check out, add an instrument to your cart and press Buy."))
        return redirect("instruments:cos_virtual")

    cont = request.user if request.user.is_authenticated else None
    adrese = list(cont.addresses.all()) if cont else []
    carduri = []
    if cont and plati.configurat():
        try:
            carduri = plati.carduri(cont)
        except stripe.StripeError:
            carduri = []  # Stripe didn't answer: a new card on Stripe's page still works
    form = ComandaForm(request.POST or None, utilizator=request.user, adrese=adrese, carduri=carduri,
                       plata_card=plati.configurat(),
                       # coming back to change something: the choices made before
                       initial=None if request.method == "POST" else _alegeri_de_dinainte(request))
    context = {
        "form": form,
        "randuri": randuri,
        "total": total(randuri),
        "zile_retur": settings.RETURN_DAYS,
        "plata_card": plati.configurat(),
        "sandbox": plati.in_sandbox(),
        # while developing, say why there's no card payment, instead of just leaving it out
        "stripe_lipsa": settings.DEBUG and not plati.configurat(),
    }

    if request.method == "POST" and form.is_valid():
        if request.POST.get("confirmat") != "da":
            # the last look: everything about the order in one window, before it's placed or paid
            return render(request, "instruments/comanda_noua.html", {**context, "revizuire": form.rezumat()})
        date_ = form.date_comanda()
        try:
            comanda = plaseaza_comanda(cos, **date_)
        except StocInsuficient:
            messages.error(request, S_A_VANDUT)
            return redirect("instruments:cos_virtual")
        if cont and form.adresa_noua and form.cleaned_data.get("salveaza"):
            _salveaza_adresa(cont, date_)

        if form.cu_cardul:
            request.session[CHEIE_PLATA] = str(comanda.cod)
            request.session[CHEIE_ALEGERI] = {
                cheie: valoare for cheie, valoare in request.POST.items() if cheie not in ("csrfmiddlewaretoken", "confirmat")
            }
            return _spre_pagina_stripe(request, comanda, form.id_card)

        s_a_comandat(request)
        confirma(comanda)  # cash on delivery: confirmed now, and the confirmation email goes
        messages.success(request, _("Thank you! Order %(numar)s is confirmed. We've emailed %(email)s.") % {
            "numar": comanda.numar, "email": comanda.email,
        })
        return redirect(comanda)

    if request.method == "POST":
        messages.error(request, _("The order wasn't placed. The notes next to the fields say what to change."))
    return render(request, "instruments/comanda_noua.html", context)


def _alegeri_de_dinainte(request):
    """The checkout's choices kept from the last time (CHEIE_ALEGERI), or None."""
    return request.session.get(CHEIE_ALEGERI) or None


def _salveaza_adresa(cont, date_):
    """A new address typed at checkout, kept in the account's address book."""
    numar = cont.addresses.count()
    Address.objects.create(
        user=cont,
        # a name it can be told apart by, in the language of the page; it can be changed later
        label=_("Home") if numar == 0 else _("Address %(numar)s") % {"numar": numar + 1},
        full_name=date_["nume"],
        phone=date_["telefon"],
        street=date_["strada"],
        city=date_["oras"],
        county=date_["judet"],
        is_default=numar == 0,
    )


def _spre_pagina_stripe(request, comanda, id_card):
    """By card: the instruments are held; now Stripe's payment page, where every card is paid, the
    saved one chosen at checkout too (id_card; it's filled in there). Its back link comes to the
    checkout, which lets the hold go and shows the same choices again (termina_plata)."""
    try:
        sesiune = plati.creeaza_sesiune(
            comanda,
            request.build_absolute_uri(reverse("instruments:plata_gata", args=[comanda.cod])),
            request.build_absolute_uri(reverse("instruments:cos_comanda")),
            id_card,
        )
    except stripe.StripeError:
        jurnal.exception("Stripe didn't make a payment page for order %s.", comanda.numar)
        renunta_la_comanda(comanda)  # back on sale, the hold deleted; the cart is still full
        request.session.pop(CHEIE_PLATA, None)
        messages.error(request, _("The card payment service didn't answer, so nothing was ordered. Try again in a minute."))
        return redirect("instruments:cos_comanda")
    comanda.stripe_session = sesiune.id
    comanda.save(update_fields=["stripe_session"])
    return spre_stripe(sesiune.url)


def spre_stripe(adresa):
    """To a Stripe page. 303 ("see other"): the usual answer to a form that leads to another
    site's page, which the browser then opens with a GET."""
    raspuns = redirect(adresa)
    raspuns.status_code = 303
    return raspuns
