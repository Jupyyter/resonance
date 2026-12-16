"""What happens to an order after it's placed: confirmed, cancelled, sent back, joined to an account.

Every change locks the order's row first (select_for_update) and checks its status again, inside a
transaction. Two things can reach the same order at once (the customer's click and Stripe's
webhook, or the background loop): the second one waits, then sees the change already made, and
does nothing. That's why these functions return True or False: only the call that made the change
sends its email.

The customer does all of it alone, with no one in the shop to approve it: cancelling an order
that hasn't left yet refunds it at once, and a return is refunded as soon as it's back.
"""
import logging

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_noop

from . import emailuri, livrare
from .models import Instrument, Order, TrackingEvent

jurnal = logging.getLogger(__name__)


def _inapoi_in_stoc(comanda):
    for rand in comanda.items.all():
        # F("stock"): the column as it is in the database, so the addition happens in SQL
        Instrument.objects.filter(pk=rand.instrument_id).update(stock=F("stock") + rand.quantity)


def _eveniment(comanda, pas, titlu, loc=""):
    TrackingEvent.objects.get_or_create(order=comanda, step=pas, defaults={
        "title": titlu, "place": loc, "happened_at": timezone.now(),
    })


def confirma(comanda):
    """The start of the journey: the workshop starts on the order, and the confirmation email goes.
    For cash on delivery, as soon as it's placed; for a card, once Stripe says it's paid."""
    livrare.avanseaza(comanda)


def confirma_plata(comanda, id_plata):
    """Waiting for payment → being prepared, once Stripe says it's paid. Returns True only for the
    call that changed it: the customer coming back from Stripe, the webhook and the background
    loop can all arrive, and only one of them sends the confirmation."""
    from . import plati  # plati imports this module

    acum = timezone.now()
    with transaction.atomic():
        actuala = Order.objects.select_for_update().filter(pk=comanda.pk).first()
        if actuala is None or actuala.status != Order.Status.PLACED:
            return False  # confirmed already, or let go (anuleaza_neplatita)
        actuala.status = Order.Status.PROCESSING
        actuala.confirmed_at = acum
        actuala.paid_at = acum
        actuala.stripe_payment = id_plata or actuala.stripe_payment
        actuala.save(update_fields=["status", "confirmed_at", "paid_at", "stripe_payment"])
    # the card and Stripe's receipt, for the page and the emails: good to have, but a Stripe
    # hiccup here mustn't undo a payment that went through
    if id_plata:
        try:
            card, chitanta = plati.detalii_plata(id_plata)
            Order.objects.filter(pk=comanda.pk).update(card=card, receipt_url=chitanta)
        except Exception:
            jurnal.warning("Couldn't read the card and receipt of order %s from Stripe.", comanda.numar, exc_info=True)
    confirma(actuala)
    comanda.refresh_from_db()
    return True


def anuleaza_neplatita(comanda):
    """Lets go of an order held for its card payment that never came: the customer went back to
    change something, the time to pay ran out, or the bank refused. Its instruments go back on
    sale and the order is deleted: for the customer it never existed, since an order paid by card
    is placed only once it's paid (it isn't in "Your orders", and no email went out about it).
    Returns True only for the call that let it go; the same order can be reached by the customer,
    the webhook and the background loop at once."""
    with transaction.atomic():
        actuala = Order.objects.select_for_update().filter(pk=comanda.pk).first()
        if actuala is None or actuala.status != Order.Status.PLACED:
            return False
        _inapoi_in_stoc(actuala)
        actuala.delete()  # its lines and its journey go with it (on_delete=CASCADE)
    return True


# the same, for an order whose card payment couldn't even start (Stripe didn't answer)
renunta_la_comanda = anuleaza_neplatita


def anuleaza(comanda):
    """The customer cancels an order that hasn't left the shop: being prepared, or waiting to be
    collected. A card payment goes back to the card at once. Returns True if this call cancelled it.

    Raises stripe.StripeError if Stripe refuses or doesn't answer: then nothing changed, and the
    page asks the customer to try again."""
    from . import plati

    with transaction.atomic():
        # locked for the whole time, so the courier can't take it while the refund is on its way
        actuala = Order.objects.select_for_update().get(pk=comanda.pk)
        if actuala.status not in (Order.Status.PROCESSING, Order.Status.READY):
            return False
        _eveniment(actuala, "anulata", gettext_noop("Cancelled at your request"))  # in English, like every step (livrare.in_limba)
        if actuala.paid_at and actuala.payment_method == Order.Payment.CARD:
            restituire = plati.ramburseaza(actuala)
            actuala.status = Order.Status.REFUNDED
            actuala.refunded_at = timezone.now()
            if restituire is not None:
                actuala.refund_id = restituire.id
                actuala.refund_status = restituire.status or ""
            _eveniment(actuala, "rambursata", livrare.RAMBURSATA_PE + (actuala.card or gettext_noop("your card")), "Stripe")
        else:
            actuala.status = Order.Status.CANCELLED  # cash on delivery: nothing was paid
        actuala.save()
        _inapoi_in_stoc(actuala)
    emailuri.anulata(actuala)
    comanda.refresh_from_db()
    return True


def porneste_retur(comanda, motiv, iban=""):
    """Delivered → being returned. A courier collects it; once it's back and checked, the refund
    goes (livrare.py's return steps). Returns True if this call started it."""
    with transaction.atomic():
        actuala = Order.objects.select_for_update().get(pk=comanda.pk)
        if not actuala.se_poate_returna:
            return False
        actuala.status = Order.Status.RETURNING
        actuala.return_started_at = timezone.now()
        actuala.return_reason = motiv
        actuala.refund_iban = iban
        actuala.save()
    livrare.avanseaza(actuala)  # the first step, "Return started", and its email
    comanda.refresh_from_db()
    return True


def actualizeaza_rambursarea(comanda):
    """A card refund still "pending" on Stripe: asks how it is now (shown on the order's page)."""
    from . import plati

    if comanda.refund_id and comanda.refund_status == "pending":
        try:
            comanda.refund_status = plati.stare_rambursare(comanda.refund_id)
            Order.objects.filter(pk=comanda.pk).update(refund_status=comanda.refund_status)
        except Exception:
            pass  # Stripe didn't answer: the page shows what it knew


def leaga_de_cont(utilizator, cod):
    """After signing up from a guest order's link: the guest orders with the account's email join
    it. The link proves the person reads that inbox (it came in an email sent there), so all
    the orders sent to it are theirs. Returns how many joined."""
    try:
        dovada = Order.objects.get(cod=cod, user__isnull=True)
    except (Order.DoesNotExist, ValidationError, ValueError):  # no such order, or not even a code
        return 0
    if dovada.email.lower() != utilizator.email.lower():
        return 0
    return Order.objects.filter(user__isnull=True, email__iexact=utilizator.email).update(user=utilizator)
