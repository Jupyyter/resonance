"""Lab 11, task 2: asking buyers, every month, to rate what they bought.

1. A purchase: an order with an account is confirmed (paid by card, or cash on delivery: its
   confirmed_at is set). The post_save signal of Order (dupa_comanda, connected in apps.py) puts a
   repeating task on the planner (programare.py) for each instrument in it: every
   CERERE_NOTA_LA_LUNI months after that moment, on its day and at its hour (the planner's new
   lunar_de_la), the account gets an email asking for a rating.
2. The email (taskuri.cere_nota, emailuri/nota.html) has five stars, numbered 1 to 5, each a link to
   the same page, /nota/<key>?nota=3: the rating is the address's parameter.
3. The page (views_note.nota) checks the parameter (a whole number from 1 to 5) and the key, and
   saves the rating as a Nota: the account, the instrument, the date. One per account and
   instrument (a database rule), however many times it was bought.
4. Once it's rated: the task stops at its next run (schedule.CancelJob), and buying it again
   doesn't start a new one. One that wasn't rated yet has one task, whatever the number of
   orders it's in: a second purchase doesn't add a second email.

The planner is in memory, so it starts empty with the server: programeaza_toate() puts back a task
for every instrument bought and not rated, counted from its first purchase.

The key in the link says which account and which instrument, signed with the site's SECRET_KEY
(django.core.signing): nobody can change it to rate in someone else's name, and the email's reader
doesn't need to log in first.
"""
import functools

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Min

from .models import Nota, Order, OrderItem

SARE = "resonance.note"  # a salt: a key signed for something else isn't valid here
ANULATE = [Order.Status.CANCELLED, Order.Status.REFUNDED]


# ---------- the link's key ----------

def cheie(utilizator_id, instrument_id):
    """The signed key of the rating links: "12:7:<signature>"."""
    return signing.Signer(salt=SARE).sign(f"{utilizator_id}:{instrument_id}")


def din_cheie(text):
    """(account id, instrument id) from a key, or None if it's not one of ours (changed by hand)."""
    try:
        utilizator, instrument = signing.Signer(salt=SARE).unsign(text).split(":")
        return int(utilizator), int(instrument)
    except (signing.BadSignature, ValueError):
        return None


def valoare_nota(text):
    """The ?nota= parameter as a rating, or None: only a whole number from 1 to 5 ("3", not
    "3.5", "-1", "6", "trei" or nothing)."""
    text = (text or "").strip()
    if not text.isdecimal() or not text.isascii():  # isdecimal alone accepts other scripts' digits
        return None
    numar = int(text)
    return numar if 1 <= numar <= 5 else None


# ---------- who bought what ----------

def cumparaturi(utilizator_id, instrument_id):
    """The instrument's lines in this account's confirmed orders, the cancelled and refunded aside."""
    return OrderItem.objects.filter(
        order__user_id=utilizator_id, instrument_id=instrument_id, order__confirmed_at__isnull=False,
    ).exclude(order__status__in=ANULATE)


def cumparari_fara_nota():
    """(account id, instrument id, first purchase) for every instrument an account bought and
    hasn't rated: what the planner needs after a restart."""
    randuri = (
        OrderItem.objects.filter(order__user__isnull=False, order__confirmed_at__isnull=False)
        .exclude(order__status__in=ANULATE)
        .values("order__user", "instrument")
        .annotate(prima=Min("order__confirmed_at"))
        .order_by("prima")
    )
    notate = set(Nota.objects.values_list("utilizator", "instrument"))
    return [(r["order__user"], r["instrument"], r["prima"]) for r in randuri
            if (r["order__user"], r["instrument"]) not in notate]


# ---------- the tasks ----------

def eticheta(utilizator_id, instrument_id):
    """The task's tag on the planner: one per account and instrument."""
    return f"nota-{utilizator_id}-{instrument_id}"


def programeaza(utilizator_id, instrument_id, moment):
    """Puts the repeating request on the planner, unless this pair has one already. Runs in the
    planner's thread (programare.de_adaugat). Returns the task, or None."""
    from . import taskuri
    from .programare import planificator, sigur

    if planificator.get_jobs(eticheta(utilizator_id, instrument_id)):
        return None
    if settings.CERERE_NOTA_DEMO_MINUTE > 0:  # for the presentation: minutes instead of months
        job = planificator.every(settings.CERERE_NOTA_DEMO_MINUTE).minutes
    else:
        job = planificator.every(settings.CERERE_NOTA_LA_LUNI).lunar_de_la(moment)
    return job.do(sigur(taskuri.cere_nota), utilizator_id, instrument_id).tag("note", eticheta(utilizator_id, instrument_id))


def programeaza_toate():
    """After a restart: a task for every instrument bought and not rated."""
    for utilizator_id, instrument_id, moment in cumparari_fara_nota():
        programeaza(utilizator_id, instrument_id, moment)


def dupa_comanda(sender, instance, created, update_fields=None, **kwargs):
    """post_save of Order: a confirmed order of an account starts the monthly requests for its
    instruments. Saved again later (each step of its journey), it changes nothing: the pairs that
    have a task keep it, and update_fields tells the saves that didn't confirm it apart.

    on_commit: an order and its lines are saved in one transaction, the order first, so its lines
    are only there once the transaction is done (and nothing starts if it's rolled back)."""
    if not instance.user_id or not instance.confirmed_at or instance.status in ANULATE:
        return
    if not created and update_fields is not None and "confirmed_at" not in update_fields:
        return
    utilizator_id, moment = instance.user_id, instance.confirmed_at

    def programeaza_comanda():
        from .programare import de_adaugat

        instrumente = OrderItem.objects.filter(order_id=instance.pk).values_list("instrument_id", flat=True)
        notate = set(Nota.objects.filter(utilizator_id=utilizator_id, instrument_id__in=list(instrumente))
                     .values_list("instrument_id", flat=True))
        for instrument_id in instrumente:
            if instrument_id not in notate:  # rated already: no new task, and no email
                de_adaugat.put(functools.partial(programeaza, utilizator_id, instrument_id, moment))

    transaction.on_commit(programeaza_comanda)
