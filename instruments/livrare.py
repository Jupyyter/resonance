"""Where an order is: the steps of its journey, and moving each order along them when their time comes.

There's no real courier here, so the journey is simulated, the way a courier's tracking page shows
it: from our Bucharest workshop, through the courier's sorting hub in Bucharest and its regional
hub, to the depot in the customer's county town, and to their door. A real shop would get the same
steps from its courier.

It takes as long as a real one, one or two working days. The workshop sets the order up in its
opening hours; the courier comes at 17:00, on working days, for what's ready; the parcel travels at
night and is delivered the next working day. So what's ordered by 14:00 on a working day arrives on
the next one, and the rest one working day later. For a presentation, settings.DELIVERY_SPEED makes
all that time pass faster.

plan() works out each step's moment from the one when the order was confirmed (or the return
started). avanseaza() writes down, as a TrackingEvent, every step whose moment has passed, changes
the order's status where a step says so, and sends that step's email. Something has to call it now
and then: the server's background loop (fundal.py), the order's page when it's opened, or the command
python manage.py livrari. After a while with none of them running, the first one catches up.

The steps are written in the table in English, whatever the language: most are written in the
background, where there's no page. They're marked with gettext_noop, so makemessages finds them,
and in_limba() translates them where they're shown (docs/limbi.md).

An order placed on the site's lab version has no address (Order.fara_detalii), so its journey has no
route: only a few general stages, without places, and nothing promises when it arrives.
"""
import logging
import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta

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


# ---------- when things happen ----------
# The days each one works (0 is Monday): the shop Monday to Saturday, the courier Monday to Friday.
# Nobody works on the public holidays, Romania's with a fixed date: (month, day).
ZILE_ATELIER, ZILE_CURIER = range(6), range(5)
SARBATORI = {(1, 1), (1, 2), (1, 6), (1, 7), (1, 24), (5, 1), (6, 1), (8, 15), (11, 30), (12, 1), (12, 25), (12, 26)}
ATELIER_DE_LA, ATELIER_PANA_LA = 10, 19  # the shop's opening hours (settings.COMPANY_INFO)
ORE_ATELIER = 3  # how long the workshop needs to check an order, set it up and pack it
ORE_RIDICARE = 4  # and until one collected from the shop waits at the counter
PRELUARE = 17  # when the courier comes to the shop: what's ready by then leaves the same day


def _la(zi, ora):
    """A day at some hour, in the shop's time zone."""
    return timezone.make_aware(datetime.combine(zi, time(ora)), timezone.get_default_timezone())


def _zi_lucratoare(zi, zile):
    """The day, if it's worked, or the first one after it that is (zile: ZILE_ATELIER, ZILE_CURIER)."""
    while zi.weekday() not in zile or (zi.month, zi.day) in SARBATORI:
        zi += timedelta(days=1)
    return zi


def _ore_de_atelier(moment, ore):
    """The moment when the workshop has worked so many hours since another one: two hours from
    Saturday at 18:00 is Monday at 11:00."""
    ramase = timedelta(hours=ore)
    while True:
        zi = _zi_lucratoare(moment.date(), ZILE_ATELIER)
        de_la, pana_la = max(moment, _la(zi, ATELIER_DE_LA)), _la(zi, ATELIER_PANA_LA)
        if de_la + ramase <= pana_la:
            return de_la + ramase
        ramase -= max(pana_la - de_la, timedelta(0))
        moment = _la(zi + timedelta(days=1), 0)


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
    cand: datetime  # when it happens, in real life (momentul(): on this site)
    stare: str = ""  # the order's status from this step on, if it changes
    email: str = ""  # the function in emailuri.py that this step sends
    reper: bool = False  # one of the few big moments drawn on the progress bar


def plan(comanda):
    """The steps of the order's journey now: to the customer, to the shop counter, or back to us,
    each with its moment. Only for a journey that has started (inceputul). It's worked out again
    each time it's needed, and comes out the same: it depends only on the order."""
    inceput = timezone.localtime(inceputul(comanda), timezone.get_default_timezone())

    def intre(zi, ora, minute, cheie):
        """That day, from that hour on, within so many minutes. Which minute is drawn from the order's
        number, so orders don't all move at once, and one order's times never change."""
        return _la(zi, ora) + timedelta(minutes=random.Random(f"{comanda.numar} {cheie}").randrange(minute))

    if comanda.return_started_at:
        oras = comanda.delivery_city or gettext_noop("your address")
        preluare = _zi_lucratoare(inceput.date() + timedelta(days=1), ZILE_CURIER)
        verificata = intre(_zi_lucratoare(preluare + timedelta(days=1), ZILE_CURIER), 12, 180, "retur_primit")
        return [
            Pas("retur_inceput", gettext_noop("Return started"), oras, inceput, email="retur_inceput", reper=True),
            Pas("retur_preluat", gettext_noop("Collected by the courier"), oras, intre(preluare, 10, 360, "retur_preluat"), reper=True),
            Pas("retur_hub", gettext_noop("At the courier's sorting hub"), "București", intre(preluare, 20, 90, "retur_hub")),
            Pas("retur_primit", gettext_noop("Back in our workshop and checked"), ATELIER, verificata, reper=True),
            Pas("rambursata", gettext_noop("Refund sent"), "Resonance, București", verificata + timedelta(minutes=30),
                stare=Order.Status.REFUNDED, email="rambursata", reper=True),
        ]

    pregatita = _ore_de_atelier(inceput, ORE_ATELIER)
    ziua_gata = pregatita.date()
    # ready after the courier's visit, or on a day without one: it leaves with the next one
    plecare = _zi_lucratoare(ziua_gata + timedelta(days=pregatita > _la(ziua_gata, PRELUARE)), ZILE_CURIER)
    sosire = _zi_lucratoare(plecare + timedelta(days=1), ZILE_CURIER)
    predata = intre(plecare, PRELUARE, 40, "predata")
    livrata = intre(sosire, 10, 420, "livrata")  # between 10:00 and 17:00

    if comanda.fara_detalii:
        return [
            # the same first key as the others': at this step the invoice goes (avanseaza)
            Pas("confirmata", gettext_noop("Order received"), "", inceput, reper=True),
            Pas("pregatire", gettext_noop("Being prepared"), "", inceput, reper=True),  # at once, like its status says
            Pas("plecata", gettext_noop("On its way"), "", predata, stare=Order.Status.SHIPPED, reper=True),
            Pas("livrata", gettext_noop("Delivered"), "", livrata, stare=Order.Status.DELIVERED, reper=True),
        ]
    pasi = [
        Pas("confirmata", gettext_noop("Order confirmed"), "Resonance, București", inceput, email="confirmata", reper=True),
        Pas("atelier", gettext_noop("Checked and set up in our workshop"), ATELIER, pregatita),
    ]
    if not comanda.by_courier:
        return pasi + [
            Pas("gata", gettext_noop("Ready to collect at the shop"), settings.COMPANY_INFO["address"], _ore_de_atelier(inceput, ORE_RIDICARE),
                stare=Order.Status.READY, email="gata_de_ridicare", reper=True),
        ]
    judet = comanda.delivery_county
    oras = comanda.delivery_city
    pasi += [
        Pas("predata", gettext_noop("Packed and handed to the courier"), "București", predata,
            stare=Order.Status.SHIPPED, email="expediata", reper=True),
        Pas("hub", gettext_noop("At the courier's sorting hub"), "București", intre(plecare, 20, 90, "hub")),
    ]
    if judet in HUB_JUDET:  # the lorries between the hubs drive every night, also before a day off
        noaptea = intre(plecare + timedelta(days=1), 3, 90, "hub_regional")
        pasi.append(Pas("hub_regional", gettext_noop("At the regional hub"), HUB_JUDET[judet], noaptea))
    if judet != "București":
        pasi.append(Pas("depozit", gettext_noop("At the local depot"), RESEDINTE.get(judet, oras), intre(sosire, 6, 60, "depozit")))
    pasi += [
        Pas("in_livrare", gettext_noop("Out for delivery"), oras, intre(sosire, 8, 60, "in_livrare"), email="in_livrare", reper=True),
        Pas("livrata", gettext_noop("Delivered"), oras, livrata, stare=Order.Status.DELIVERED, email="livrata", reper=True),
    ]
    return pasi


def inceputul(comanda):
    """When the current journey started: the return, or the confirmation. None: not started."""
    return comanda.return_started_at or comanda.confirmed_at


def momentul(comanda, pas):
    """When the step happens on this site: at its moment, or, with DELIVERY_SPEED 600, after a 600th
    of the time it takes in real life."""
    inceput = inceputul(comanda)
    return inceput + (pas.cand - inceput) / settings.DELIVERY_SPEED


def estimare(comanda):
    """When the journey should end: delivered, ready to collect, or refunded. None if it has ended
    or hasn't started, or if nobody can tell (no address)."""
    if comanda.fara_detalii or not inceputul(comanda) or comanda.status in (Order.Status.DELIVERED, Order.Status.READY,
                                                     Order.Status.CANCELLED, Order.Status.REFUNDED):
        return None
    return momentul(comanda, plan(comanda)[-1])


def ar_ajunge():
    """When an order placed now would arrive: what an instrument's page says."""
    return estimare(Order(confirmed_at=timezone.now()))


def traseu(comanda):
    """The journey as the order's page shows it: every step, with when it happened, or when it
    should. The ones that happened come from the TrackingEvent table; the rest from the plan.
    Nothing for an order without an address: its page has only the big moments (repere)."""
    if comanda.fara_detalii:
        return []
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
        if c.paid_at is None and not c.fara_detalii:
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
