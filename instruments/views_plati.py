"""Card payments, the pages: coming back from Stripe, paying an order that's still waiting, and
Stripe's webhook. What talks to Stripe is in plati.py.
"""
import logging
import traceback

import stripe
from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import emailuri, plati
from .cos import Cos
from .models import Order
from .views_comenzi import _dupa_cod
from .views_cos import CHEIE_ALEGERI, CHEIE_PLATA, spre_stripe

jurnal = logging.getLogger(__name__)


def plata_gata(request, cod):
    """/comanda/<cod>/platita: where Stripe sends the customer after paying (or after the bank's
    check, for a saved card).

    Arriving here proves nothing (anyone can type the address), so the payment is checked with
    Stripe itself, through the ids saved on the order. Paid: the order is placed, the cart emptied,
    and the order's own page opens. Not paid: nothing was ordered, and the checkout opens again,
    with the cart as it was.
    """
    comanda = _dupa_cod(cod)
    try:
        schimbare = plati.sincronizeaza(comanda)
    except stripe.StripeError:
        messages.warning(request, _("We couldn't check the payment with Stripe just now. Reload this page in a minute."))
        return redirect(comanda)
    a_acestui_browser = request.session.get(CHEIE_PLATA) == str(comanda.cod)
    if schimbare == "anulata":
        # let go (comenzi.anuleaza_neplatita): the order is gone, the cart still has its instruments
        if a_acestui_browser:
            del request.session[CHEIE_PLATA]
        messages.error(request, _("The payment didn't go through, so nothing was ordered and nothing was charged. Your cart is as it was: try again, or pay another way."))
        return redirect("instruments:cos_comanda")
    if comanda.paid_at:
        if a_acestui_browser:
            Cos(request).goleste()  # its instruments are in the order now
            request.session.pop(CHEIE_PLATA, None)
            request.session.pop(CHEIE_ALEGERI, None)
        messages.success(request, _("Paid. Thank you! Order %(numar)s is confirmed, and we've emailed %(email)s.") % {
            "numar": comanda.numar, "email": comanda.email,
        })
    elif comanda.asteapta_plata:
        messages.info(request, _("Stripe hasn't confirmed the payment yet. This page will show it once it does."))
    return redirect(comanda)


@require_POST
def plateste(request, cod):
    """"Pay now" on an order still waiting: back to the same Stripe page, while it's open."""
    comanda = _dupa_cod(cod)
    if not comanda.asteapta_plata or not comanda.stripe_session:
        return redirect(comanda)
    try:
        schimbare = plati.sincronizeaza(comanda)
        sesiune = plati.citeste_sesiune(comanda.stripe_session) if schimbare is None else None
    except stripe.StripeError:
        messages.error(request, _("The card payment service didn't answer. Try again in a minute."))
        return redirect(comanda)
    if schimbare == "platita":
        messages.success(request, _("This order is already paid. Thank you!"))
    elif schimbare == "anulata":
        messages.info(request, _("The time to pay ran out, so nothing was ordered and the instruments are back on sale."))
        return redirect("instruments:cos_virtual")
    elif sesiune is not None and sesiune.status == "open":
        return spre_stripe(sesiune.url)
    return redirect(comanda)


@csrf_exempt  # Stripe's servers can't have our CSRF token; the signature proves who sent it
@require_POST
def stripe_webhook(request):
    """/plata/stripe: Stripe tells the site what happened to a payment, server to server.

    It matters when the customer closes the page before coming back. Every event is signed
    with STRIPE_WEBHOOK_SECRET; an unsigned or wrongly signed one is refused. Stripe retries an
    event until it gets a 200, so the same event can arrive twice: sincronizeaza() does nothing
    the second time.
    """
    if not settings.STRIPE_WEBHOOK_SECRET:
        return HttpResponse("Webhooks aren't set up on this site.", status=400)
    try:
        eveniment = plati.verifica_eveniment(request.body, request.headers.get("Stripe-Signature"))
    except (ValueError, stripe.SignatureVerificationError):
        jurnal.warning("Refused a Stripe webhook with a missing or wrong signature.")
        return HttpResponse(status=400)

    obiect = eveniment.data.object
    comanda = None
    if eveniment.type.startswith("checkout.session."):
        comanda = Order.objects.filter(stripe_session=obiect.id).first()
    elif eveniment.type.startswith("payment_intent."):
        comanda = Order.objects.filter(stripe_payment=obiect.id).first()
    if comanda is not None:
        try:
            plati.sincronizeaza(comanda)  # it asks Stripe again: the event only says where to look
        except Exception:
            # Lab 7, task 3: Stripe says a payment changed, and the site couldn't record it. The
            # customer may have paid for an order still shown as waiting, which the background check
            # could even let go after 35 minutes, instruments back on sale, money still taken. The
            # admins are told at once, with the error, to settle it in Stripe's Dashboard by hand.
            eroare = traceback.format_exc()
            # CRITICAL (lab 7, task 4): money may have moved without the shop knowing
            jurnal.critical("Stripe's event %s for order %s couldn't be recorded.", eveniment.type, comanda.numar, exc_info=True)
            emailuri.catre_admini(
                f"A card payment couldn't be recorded: order {comanda.numar}",
                [
                    f"Stripe told the site about the payment of order {comanda.numar}, and recording it failed. "
                    "The customer may have paid for an order the site still shows as waiting for payment.",
                    "Look the payment up in Stripe's Dashboard: if it's paid, check the order in the admin; "
                    "Stripe sends the event again for up to three days, and each try that fails sends this email again.",
                ],
                detalii=[
                    ("Order", f"{comanda.numar}, {comanda.email}"),
                    ("Total", emailuri.lei(comanda.total())),
                    ("Stripe event", f"{eveniment.type} ({eveniment.id})"),
                    ("Stripe payment", comanda.stripe_session or comanda.stripe_payment),
                ],
                eroare=eroare,
            )
            return HttpResponse(status=500)  # Stripe tries again later
    return HttpResponse(status=200)
