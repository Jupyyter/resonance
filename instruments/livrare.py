"""Where an order is: the steps of its journey, and moving each order along them when their time comes.

There's no real courier here, so the journey is simulated, the way a courier's tracking page shows
it: from our Bucharest workshop, through the courier's sorting hub in Bucharest and its regional
hub, to the depot in the customer's county town, and to their door. A real delivery takes about two
days; settings.DELIVERY_SECONDS_PER_HOUR makes each of those hours last a few seconds, so an order
arrives in minutes. A real shop would set it to 3600 and get real updates from its courier.

Each step has its time, counted from the moment the order was confirmed (or the return started).
avanseaza() writes down, as a TrackingEvent, every step whose time has passed, changes the order's
status where a step says so, and sends that step's email. Something has to call it now and then:
the server's background loop (fundal.py), the order's page when it's opened, or the command
python manage.py livrari.

The steps are written in the table in English, whatever the language: most are written in the
background, where there's no page. They're marked with gettext_noop, so makemessages finds them,
and in_limba() translates them where they're shown (docs/limbi.md).
"""
import logging
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext, gettext_noop

from . import emailuri
from .models import Instrument, Order, TrackingEvent

jurnal = logging.getLogger(__name__)

# The town each county is run from: the courier's local depot is there.
RESEDINTE = {
    "Alba": "Alba Iulia", "Arad": "Arad", "Argeș": "Pitești", "Bacău": "Bacău", "Bihor": "Oradea",
    "Bistrița-Năsăud": "Bistrița", "Botoșani": "Botoșani", "Brăila": "Brăila", "Brașov": "Brașov",
    "București": "București", "Buzău": "Buzău", "Călărași": "Călărași", "Caraș-Severin": "Reșița",
    "Cluj": "Cluj-Napoca", "Constanța": "Constanța", "Covasna": "Sfântu Gheorghe", "Dâmbovița": "Târgoviște",
    "Dolj": "Craiova", "Galați": "Galați", "Giurgiu": "Giurgiu", "Gorj": "Târgu Jiu", "Harghita": "Miercurea Ciuc",
    "Hunedoara": "Deva", "Ialomița": "Slobozia", "Iași": "Iași", "Ilfov": "Buftea", "Maramureș": "Baia Mare",
    "Mehedinți": "Drobeta-Turnu Severin", "Mureș": "Târgu Mureș", "Neamț": "Piatra Neamț", "Olt": "Slatina",
    "Prahova": "Ploiești", "Sălaj": "Zalău", "Satu Mare": "Satu Mare", "Sibiu": "Sibiu", "Suceava": "Suceava",
    "Teleorman": "Alexandria", "Timiș": "Timișoara", "Tulcea": "Tulcea", "Vâlcea": "Râmnicu Vâlcea",
    "Vaslui": "Vaslui", "Vrancea": "Focșani",
}

# The courier's regional hubs, one for each of Romania's development regions, and their counties.
# București and Ilfov need none: they're served straight from the Bucharest hub.
HUBURI = {
    "Pitești": ["Argeș", "Călărași", "Dâmbovița", "Giurgiu", "Ialomița", "Prahova", "Teleorman"],
    "Constanța": ["Brăila", "Buzău", "Constanța", "Galați", "Tulcea", "Vrancea"],
    "Iași": ["Bacău", "Botoșani", "Iași", "Neamț", "Suceava", "Vaslui"],
    "Craiova": ["Dolj", "Gorj", "Mehedinți", "Olt", "Vâlcea"],
    "Timișoara": ["Arad", "Caraș-Severin", "Hunedoara", "Timiș"],
    "Cluj-Napoca": ["Bihor", "Bistrița-Năsăud", "Cluj", "Maramureș", "Satu Mare", "Sălaj"],
    "Brașov": ["Alba", "Brașov", "Covasna", "Harghita", "Mureș", "Sibiu"],
}
HUB_JUDET = {judet: hub for hub, judete in HUBURI.items() for judet in judete}

ATELIER = gettext_noop("Resonance workshop, București")
RAMBURSATA_PE = "Refund sent to "  # and the card: "Refund sent to Visa •••• 4242" (comenzi.anuleaza)


def in_limba(text):
    """A step's title or place, kept in English in the table, in the page's language. The names of
    the towns are the same in both."""
    if text.startswith(RAMBURSATA_PE):
        return gettext("Refund sent to %(card)s") % {"card": in_limba(text.removeprefix(RAMBURSATA_PE))}
    return gettext(text) if text else ""  # gettext("") is the .po file's header, not an empty text


@dataclass
class Pas:
    """One step of a journey."""

    cheie: str  # stored as TrackingEvent.step, so the same step is never written twice
    titlu: str
    loc: str
    ore: float  # hours after the journey starts; times DELIVERY_SECONDS_PER_HOUR in seconds
    stare: str = ""  # the order's status from this step on, if it changes
    email: str = ""  # the function in emailuri.py that this step sends
    reper: bool = False  # one of the few big moments drawn on the progress bar


def plan(comanda):
    """The steps of the order's journey now: to the customer, to the shop counter, or back to us."""
    if comanda.return_started_at:
        oras = comanda.delivery_city or gettext_noop("your address")
        return [
            Pas("retur_inceput", gettext_noop("Return started"), oras, 0, email="retur_inceput", reper=True),
            Pas("retur_preluat", gettext_noop("Collected by the courier"), oras, 8, reper=True),
            Pas("retur_hub", gettext_noop("At the courier's sorting hub"), "București", 20),
            Pas("retur_primit", gettext_noop("Back in our workshop and checked"), ATELIER, 26, reper=True),
            Pas("rambursata", gettext_noop("Refund sent"), "Resonance, București", 26.5, stare=Order.Status.REFUNDED, email="rambursata", reper=True),
        ]
    inceput = [
        Pas("confirmata", gettext_noop("Order confirmed"), "Resonance, București", 0, email="confirmata", reper=True),
        Pas("atelier", gettext_noop("Checked and set up in our workshop"), ATELIER, 3),
    ]
    if not comanda.by_courier:
        return inceput + [
            Pas("gata", gettext_noop("Ready to collect at the shop"), settings.COMPANY_INFO["address"], 5,
                stare=Order.Status.READY, email="gata_de_ridicare", reper=True),
        ]
    judet = comanda.delivery_county
    oras = comanda.delivery_city
    pasi = inceput + [
        Pas("predata", gettext_noop("Packed and handed to the courier"), "București", 6, stare=Order.Status.SHIPPED, email="expediata", reper=True),
        Pas("hub", gettext_noop("At the courier's sorting hub"), "București", 10),
    ]
    if judet in HUB_JUDET:
        pasi.append(Pas("hub_regional", gettext_noop("At the regional hub"), HUB_JUDET[judet], 20))
    if judet != "București":
        pasi.append(Pas("depozit", gettext_noop("At the local depot"), RESEDINTE.get(judet, oras), 30))
    pasi += [
        Pas("in_livrare", gettext_noop("Out for delivery"), oras, 36, email="in_livrare", reper=True),
        Pas("livrata", gettext_noop("Delivered"), oras, 38, stare=Order.Status.DELIVERED, email="livrata", reper=True),
    ]
    return pasi


def inceputul(comanda):
    """When the current journey started: the return, or the confirmation. None: not started."""
    return comanda.return_started_at or comanda.confirmed_at


def momentul(comanda, pas):
    return inceputul(comanda) + timedelta(seconds=pas.ore * settings.DELIVERY_SECONDS_PER_HOUR)


def estimare(comanda):
    """When the journey should end: delivered, ready to collect, or refunded. None if it has ended
    or hasn't started."""
    if not inceputul(comanda) or comanda.status in (Order.Status.DELIVERED, Order.Status.READY,
                                                     Order.Status.CANCELLED, Order.Status.REFUNDED):
        return None
    return momentul(comanda, plan(comanda)[-1])


def traseu(comanda):
    """The journey as the order's page shows it: every step, with when it happened, or when it
    should. The ones that happened come from the TrackingEvent table; the rest from the plan."""
    facute = {e.step: e for e in comanda.events.all()}
    randuri = []
    # the steps of an earlier journey (the delivery, before a return) first, as they happened
    plan_acum = plan(comanda) if inceputul(comanda) else []
    chei_plan = {p.cheie for p in plan_acum}
    for e in facute.values():
        if e.step not in chei_plan:
            randuri.append({"titlu": in_limba(e.title), "loc": in_limba(e.place), "cand": e.happened_at, "gata": True, "reper": False})
    oprita = comanda.status == Order.Status.CANCELLED
    for pas in plan_acum:
        if pas.cheie in facute:
            e = facute[pas.cheie]
            randuri.append({"titlu": in_limba(e.title), "loc": in_limba(e.place), "cand": e.happened_at, "gata": True, "reper": pas.reper})
        elif not oprita and comanda.status != Order.Status.REFUNDED:
            randuri.append({"titlu": in_limba(pas.titlu), "loc": in_limba(pas.loc), "cand": momentul(comanda, pas), "gata": False, "reper": pas.reper})
    randuri.sort(key=lambda r: r["cand"])
    return randuri


def repere(comanda):
    """The few big moments for the progress bar: [(title, done)], in order."""
    if not inceputul(comanda):
        return []
    facute = set(comanda.events.values_list("step", flat=True))
    return [(in_limba(p.titlu), p.cheie in facute) for p in plan(comanda) if p.reper]


# ---------- moving the orders along ----------


def avanseaza(comanda, acum=None):
    """Writes down every step of the order whose time has come, changes its status, and sends the
    emails. Returns the steps it wrote. Safe to call from two places at once: the order's row is
    locked while it's done, and each step is written once (TrackingEvent's unique constraint)."""
    acum = acum or timezone.now()
    noi = []
    with transaction.atomic():
        c = Order.objects.select_for_update().get(pk=comanda.pk)
        if not inceputul(c) or c.status in (Order.Status.CANCELLED, Order.Status.PLACED):
            return []
        facute = set(c.events.values_list("step", flat=True))
        for pas in plan(c):
            if pas.cheie in facute:
                continue
            cand = momentul(c, pas)
            if cand > acum:
                break  # the steps are in order: the ones after this one aren't due either
            if pas.cheie == "rambursata" and not _ramburseaza_returul(c):
                break  # the refund didn't go through (Stripe didn't answer): tried again next time
            try:
                with transaction.atomic():
                    TrackingEvent.objects.create(order=c, step=pas.cheie, title=pas.titlu, place=pas.loc, happened_at=cand)
            except IntegrityError:
                continue  # written by someone else just now
            _schimba_starea(c, pas, cand)
            noi.append(pas)
        if noi:
            c.save()
    # The emails go after the changes are saved. When several steps came due at once (nobody
    # looked for a while), only the last one's email goes: three emails in a second say nothing.
    cu_email = [p for p in noi if p.email]
    if cu_email:
        getattr(emailuri, cu_email[-1].email)(c)
    if any(p.cheie == "confirmata" for p in noi):
        # lab 10: the invoice, once, when the order is confirmed (whichever email went with it)
        from .facturi import trimite_factura  # here: facturi imports emailuri, like this module

        try:
            trimite_factura(c)
        except Exception:
            # ERROR: the order is fine, only its invoice is missing; someone should make it again
            jurnal.exception("Couldn't make or send the invoice of order %s.", c.numar)
    comanda.refresh_from_db()
    return noi


def _schimba_starea(c, pas, cand):
    if not pas.stare:
        return
    c.status = pas.stare
    if pas.stare == Order.Status.DELIVERED:
        c.delivered_at = cand
        if c.paid_at is None:
            c.paid_at = cand  # cash on delivery: paid to the courier, now
    elif pas.stare == Order.Status.REFUNDED:
        c.refunded_at = cand
        # back in the shop, so back on sale
        for rand in c.items.all():
            Instrument.objects.filter(pk=rand.instrument_id).update(stock=F("stock") + rand.quantity)


def _ramburseaza_returul(c):
    """The refund at the end of a return: to the card through Stripe, or (paid in cash) by bank
    transfer to the IBAN the customer gave. Returns False if Stripe didn't answer."""
    if c.refund_id or c.payment_method != Order.Payment.CARD:
        return True  # refunded already, or paid in cash: the bank transfer is ours to make, recorded as sent
    from . import plati  # here: plati is only needed for card orders, and imports Stripe

    try:
        restituire = plati.ramburseaza(c)
    except Exception:  # stripe.StripeError and network errors: try again on the next pass
        jurnal.exception("The refund for order %s didn't go through; trying again later.", c.numar)
        return False
    if restituire is not None:
        c.refund_id = restituire.id
        c.refund_status = restituire.status or ""
    return True


def avanseaza_toate(acum=None):
    """avanseaza() for every order that's still moving. Returns how many steps were written."""
    acum = acum or timezone.now()
    pasi = 0
    for comanda in Order.objects.filter(status__in=[Order.Status.PROCESSING, Order.Status.SHIPPED, Order.Status.RETURNING]):
        try:
            pasi += len(avanseaza(comanda, acum))
        except Exception:
            jurnal.exception("Couldn't move order %s along.", comanda.numar)
    return pasi
