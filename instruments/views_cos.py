"""The cart and checkout: /cos_virtual, the buttons that change the cart, and placing an order.
The cart itself is in cos.py; what happens to an order afterwards, in views_comenzi.py.

Every change to the cart is a POST, from a form with a CSRF token. A GET only shows pages, so a
link, a preview or a browser loading pages ahead can never change a cart.
"""
import logging

import stripe
from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import plati
from .comenzi import anuleaza_neplatita, confirma, renunta_la_comanda
from .cos import Cos, StocInsuficient, plaseaza_comanda, total
from .forms import ComandaForm
from .models import Address, Instrument, Order

jurnal = logging.getLogger(__name__)


def _numar(text, implicit):
    """The quantity typed in a form; a missing or mistyped one counts as `implicit`."""
    try:
        return int(text)
    except (TypeError, ValueError):
        return implicit


def _spune_ce_s_a_schimbat(request, schimbate):
    for instrument in schimbate:
        if instrument is None:
            messages.warning(request, "An instrument in your cart is no longer sold here, so it was taken out.")
        elif instrument.stock == 0:
            messages.warning(request, f"The {instrument.name} sold out since you added it, so it was taken out.")
        else:
            messages.warning(request, f"Only {instrument.stock} of the {instrument.name} left now: your cart was changed to that.")


@require_POST
def adauga(request, id):
    """"Add to cart" on the product page."""
    instrument = get_object_or_404(Instrument, pk=id)
    _dupa_plata(request)  # a payment still open was for the cart as it was: it's closed first
    cos = Cos(request)
    cerut = max(1, _numar(request.POST.get("cantitate"), 1))
    if instrument.out_of_stock:
        messages.error(request, f"The {instrument.name} is sold out.")
    else:
        inainte = cos.cantitate(instrument)
        acum = cos.adauga(instrument, cerut)
        if acum - inainte < cerut:
            messages.warning(
                request,
                f"We have {instrument.stock} of the {instrument.name}, and all of them are in your cart now.",
            )
        else:
            cate = f"{cerut} × " if cerut > 1 else ""
            messages.success(request, f"Added to your cart: {cate}{instrument.name}.")
    inapoi = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(inapoi, allowed_hosts={request.get_host()}):
        return redirect(inapoi)
    return redirect(instrument)  # redirect() with a model goes to its get_absolute_url()


@require_POST
def modifica(request, id):
    """A new quantity on the cart page; 0 takes it out."""
    instrument = get_object_or_404(Instrument, pk=id)
    _dupa_plata(request)
    cos = Cos(request)
    cerut = max(0, _numar(request.POST.get("cantitate"), cos.cantitate(instrument)))
    acum = cos.seteaza(instrument, cerut)
    if acum == 0:
        messages.info(request, f"The {instrument.name} is out of your cart.")
    elif acum < cerut:
        messages.warning(request, f"We have only {instrument.stock} of the {instrument.name}.")
    return redirect("instruments:cos_virtual")


@require_POST
def scoate(request, id):
    _dupa_plata(request)
    cos = Cos(request)
    cos.scoate(id)
    instrument = Instrument.objects.filter(pk=id).first()
    if instrument:
        messages.info(request, f"The {instrument.name} is out of your cart.")
    return redirect("instruments:cos_virtual")


def cos_virtual(request):
    """/cos_virtual: the cart page."""
    rezervate = _dupa_plata(request)
    randuri, schimbate = Cos(request).randuri(rezervate)
    _spune_ce_s_a_schimbat(request, schimbate)
    return render(request, "instruments/cos.html", {
        "randuri": randuri,
        "total": total(randuri),
        "numar": sum(r.cantitate for r in randuri),
    })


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


def termina_plata(request):
    """Settles this browser's card payment, if it has one. Returns the order if it turned out to
    be paid (the cart is emptied then), or None (no payment, or the hold let go). Raises
    stripe.StripeError if Stripe can't be asked: then nothing changes."""
    cod = request.session.get(CHEIE_PLATA)
    if not cod:
        return None
    comanda = Order.objects.filter(cod=cod).first()
    if comanda is not None and comanda.status == Order.Status.PLACED:
        try:
            # closed first: once it's closed, nobody can pay a hold about to be let go
            if comanda.stripe_session:
                plati.expira_sesiune(comanda.stripe_session)
            elif comanda.stripe_payment:
                plati.anuleaza_plata(comanda.stripe_payment)
        except stripe.InvalidRequestError:
            # Stripe refuses when it can't be closed: paid already, or closed already. Ask which.
            plati.sincronizeaza(comanda)
        anuleaza_neplatita(comanda)  # does nothing if it was paid in the meantime
        comanda = Order.objects.filter(cod=cod).first()
    del request.session[CHEIE_PLATA]
    if comanda is not None and comanda.paid_at:
        Cos(request).goleste()
        request.session.pop(CHEIE_ALEGERI, None)
        return comanda
    return None


def _dupa_plata(request):
    """termina_plata() for the cart's pages. If Stripe didn't answer, the hold stays, and its
    instruments are counted as still in stock for this cart, so it isn't cut down to what's left."""
    try:
        platita = termina_plata(request)
    except stripe.StripeError:
        jurnal.warning("Couldn't settle a card payment with Stripe.", exc_info=True)
        messages.warning(request, "The card payment service didn't answer, so the payment you started is still open. Try again in a minute.")
        comanda = Order.objects.filter(cod=request.session.get(CHEIE_PLATA)).first()
        return {str(r.instrument_id): r.quantity for r in comanda.items.all()} if comanda else {}
    if platita is not None:
        messages.success(request, f"Order {platita.pk} is paid. Thank you! Its instruments left your cart.")
    return {}


def plaseaza(request):
    """/cos/comanda: checkout. Open to everyone, like on any shop: a guest types an email address
    and an address; an account picks its saved address and card.

    Sending the form doesn't place anything yet: a valid form comes back with a window showing
    the whole order (revizuire). Only its button, which sends the form again with confirmat=da,
    places it: at once for cash; for a card, once Stripe says it's paid."""
    try:
        platita = termina_plata(request)  # back from Stripe without paying, or here again meanwhile
    except stripe.StripeError:
        jurnal.warning("Couldn't settle a card payment with Stripe.", exc_info=True)
        messages.error(request, "The card payment service didn't answer, so the payment you started is still open. Try again in a minute.")
        return redirect("instruments:cos_virtual")
    if platita is not None:
        messages.success(request, f"Order {platita.pk} is paid already. Thank you!")
        return redirect(platita)

    cos = Cos(request)
    randuri, schimbate = cos.randuri()
    if schimbate:
        # the visitor should see the new cart before ordering it
        _spune_ce_s_a_schimbat(request, schimbate)
        return redirect("instruments:cos_virtual")
    if not randuri:
        messages.info(request, "Your cart is empty: add an instrument first.")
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
            messages.error(request, "Someone bought some of these while you were ordering. Here's what's left.")
            return redirect("instruments:cos_virtual")
        if cont and form.adresa_noua and form.cleaned_data.get("salveaza"):
            _salveaza_adresa(cont, date_)

        if form.cu_cardul:
            request.session[CHEIE_PLATA] = str(comanda.cod)
            request.session[CHEIE_ALEGERI] = {
                cheie: valoare for cheie, valoare in request.POST.items() if cheie not in ("csrfmiddlewaretoken", "confirmat")
            }
            if form.id_card:
                return _plateste_cu_cardul_salvat(request, cos, comanda, form.id_card)
            return _spre_pagina_stripe(request, comanda)

        cos.goleste()
        request.session.pop(CHEIE_ALEGERI, None)
        confirma(comanda)  # cash on delivery: confirmed now, and the confirmation email goes
        messages.success(request, f"Thank you! Order {comanda.pk} is confirmed. We've emailed {comanda.email}.")
        return redirect(comanda)

    if request.method == "POST":
        messages.error(request, "The order wasn't placed. The notes next to the fields say what to change.")
    return render(request, "instruments/comanda_noua.html", context)


def _alegeri_de_dinainte(request):
    """The checkout's choices kept from the last time (CHEIE_ALEGERI), or None."""
    return request.session.get(CHEIE_ALEGERI) or None


def _salveaza_adresa(cont, date_):
    """A new address typed at checkout, kept in the account's address book."""
    numar = cont.addresses.count()
    Address.objects.create(
        user=cont,
        label="Home" if numar == 0 else f"Address {numar + 1}",
        full_name=date_["nume"],
        phone=date_["telefon"],
        street=date_["strada"],
        city=date_["oras"],
        county=date_["judet"],
        is_default=numar == 0,
    )


def _spre_pagina_stripe(request, comanda):
    """A new card: the instruments are held; now Stripe's payment page. Its back link comes to the
    checkout, which lets the hold go and shows the same choices again (termina_plata)."""
    try:
        sesiune = plati.creeaza_sesiune(
            comanda,
            request.build_absolute_uri(reverse("instruments:plata_gata", args=[comanda.cod])),
            request.build_absolute_uri(reverse("instruments:cos_comanda")),
        )
    except stripe.StripeError:
        jurnal.exception("Stripe didn't make a payment page for order %s.", comanda.pk)
        renunta_la_comanda(comanda)  # back on sale, the hold deleted; the cart is still full
        request.session.pop(CHEIE_PLATA, None)
        messages.error(request, "The card payment service didn't answer, so nothing was ordered. Try again in a minute.")
        return redirect("instruments:cos_comanda")
    comanda.stripe_session = sesiune.id
    comanda.save(update_fields=["stripe_session"])
    return spre_stripe(sesiune.url)


def _plateste_cu_cardul_salvat(request, cos, comanda, id_card):
    """A saved card: charged at once, on this page. If the bank wants the customer to confirm it
    (3D Secure), Stripe's page for that, and back to plata_gata after."""
    try:
        plata = plati.plateste_cu_cardul_salvat(
            comanda, id_card, request.build_absolute_uri(reverse("instruments:plata_gata", args=[comanda.cod]))
        )
    except stripe.CardError as eroare:
        renunta_la_comanda(comanda)
        request.session.pop(CHEIE_PLATA, None)
        messages.error(request, f"{eroare.user_message or 'Your bank refused the payment.'} Nothing was charged: try another card.")
        return redirect("instruments:cos_comanda")
    except stripe.StripeError:
        jurnal.exception("Stripe didn't take the payment for order %s.", comanda.pk)
        renunta_la_comanda(comanda)
        request.session.pop(CHEIE_PLATA, None)
        messages.error(request, "The card payment service didn't answer, so nothing was ordered. Try again in a minute.")
        return redirect("instruments:cos_comanda")
    comanda.stripe_payment = plata.id
    comanda.save(update_fields=["stripe_payment"])
    if plata.status == "requires_action" and plata.next_action and plata.next_action.redirect_to_url:
        return spre_stripe(plata.next_action.redirect_to_url.url)
    return redirect("instruments:plata_gata", cod=comanda.cod)


def spre_stripe(adresa):
    """To a Stripe page. 303 ("see other"): the usual answer to a form that leads to another
    site's page, which the browser then opens with a GET."""
    raspuns = redirect(adresa)
    raspuns.status_code = 303
    return raspuns
