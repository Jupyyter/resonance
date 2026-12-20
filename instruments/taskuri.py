"""Lab 9: what each scheduled task does. When they run is in programare.py and settings.py.
Lab 11, task 2: the rating requests (cere_nota; note.py starts them).

Each one can also be run by hand, right away: python manage.py programare --acum <name>
(the names: neconfirmati, newsletter, stoc, curatenie, arhiva, date-lipsa, note).
"""
import logging
import random
import zipfile
from datetime import timedelta
from pathlib import Path

import schedule
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core import serializers
from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from . import emailuri, monede, note
from .grupuri import PRODUSE
from .models import Accesare, Instrument, Nota, Profile, User
from .vocabular import minute

jurnal = logging.getLogger(__name__)


# ---------- task 3.1: the accounts that never confirmed their email ----------

def sterge_neconfirmati():
    """Every K minutes: deletes the accounts made more than T minutes ago whose email was never
    confirmed (lab 7's link). Each one is written to the log. Returns how many."""
    prag = timezone.now() - timedelta(minutes=settings.NECONFIRMATI_STERSI_DUPA_MINUTE)
    # staff and superusers are made in code, confirmed; this only makes sure no mistake removes one
    vechi = User.objects.filter(email_confirmat=False, date_joined__lt=prag, is_staff=False, is_superuser=False)
    sterse = 0
    for utilizator in vechi:
        # WARNING, not INFO: an account disappears, and someone looking for it later finds why here
        jurnal.warning(
            "Deleted the account %s (%s, id %s): signed up %s and never confirmed the email.",
            utilizator.username, utilizator.email, utilizator.pk,
            timezone.localtime(utilizator.date_joined).strftime("%d.%m.%Y %H:%M"),
        )
        utilizator.delete()
        sterse += 1
    return sterse


# ---------- task 3.2: the newsletter ----------

def _instrument_pentru_email(instrument):
    """Its name, price and category, in the language active now (the reader's) and its currency."""
    return {
        "nume": instrument.name,
        "pret": monede.pret(instrument.price),
        "link": emailuri.adresa_completa(instrument.get_absolute_url()),
        "categorie": instrument.category.nume_local,
        "stoc": instrument.stock,
    }


def continut_newsletter(utilizator, azi=None, noroc=None):
    """What one account's newsletter says. Made fresh each time, from the shop as it is today:

    - the instrument of the week: one in stock, drawn at random each time;
    - new in the shop: what was added in the last 7 days;
    - picked for you: three in stock from the category the account likes most (its profile), or,
      without one, the best rated; never the instrument of the week again;
    - the last pieces: instruments with STOC_SCAZUT or fewer left;
    - the week's number in the subject, so two newsletters never look the same.

    So it changes from one week to the next (the stock, the new ones, the draw) and from one
    account to another (the category). noroc: a random.Random, for the tests."""
    azi = azi or timezone.localdate()
    noroc = noroc or random.Random()
    in_stoc = Instrument.objects.filter(stock__gt=0).select_related("category")
    al_saptamanii = noroc.choice(list(in_stoc)) if in_stoc.exists() else None

    noi = list(in_stoc.filter(date_added__gte=timezone.now() - timedelta(days=7)).order_by("-date_added")[:4])
    profil = Profile.objects.filter(user=utilizator).select_related("favorite_category").first()
    categorie = profil.favorite_category if profil and profil.favorite_category else None
    alese = in_stoc.exclude(pk=getattr(al_saptamanii, "pk", None))
    if categorie:
        alese = list(alese.filter(category=categorie).order_by("?")[:3])
    else:
        alese = list(alese.annotate(nota=Avg("reviews__rating"), cate=Count("reviews"))
                     .filter(cate__gt=0).order_by("-nota", "-cate")[:3])
    ultimele = list(in_stoc.filter(stock__lte=settings.STOC_SCAZUT).order_by("stock", "name")[:4])

    an, saptamana, zi = azi.isocalendar()
    return {
        "utilizator": utilizator,
        "numar": f"{an}/{saptamana}",
        "al_saptamanii": al_saptamanii and _instrument_pentru_email(al_saptamanii),
        "noi": [_instrument_pentru_email(i) for i in noi],
        "categorie": categorie.nume_local if categorie else "",
        "alese": [_instrument_pentru_email(i) for i in alese],
        "ultimele": [_instrument_pentru_email(i) for i in ultimele],
        "link_produse": emailuri.adresa_completa("/produse"),
    }


def destinatari_newsletter():
    """Every account older than X minutes that can get email: a confirmed address, not blocked."""
    prag = timezone.now() - timedelta(minutes=settings.NEWSLETTER_VECHIME_MINUTE)
    return (User.objects.filter(date_joined__lte=prag, is_active=True, blocat=False, email_confirmat=True)
            .exclude(email="").order_by("pk"))


def trimite_newsletter():
    """Every Z at O: the newsletter, to each account older than X minutes, in the language of each.
    Returns how many went."""
    trimise = 0
    noroc = random.Random()
    for utilizator in destinatari_newsletter():
        with translation.override(utilizator.limba):
            context = continut_newsletter(utilizator, noroc=noroc)
            subiect = _("Resonance this week, no. %(numar)s") % {"numar": context["numar"]}
            if emailuri.trimite(utilizator.email, subiect, "newsletter", context):
                trimise += 1
    jurnal.info("Newsletter sent to %s accounts.", trimise)
    return trimise


# ---------- task 3.3, ours: low stock, every M minutes ----------

def _rest_in_stoc(instrument):
    """ "2 left; distributor Audio Nord, comenzi@audionord.example" """
    rest = _("%(numar)s left") % {"numar": instrument.stock}
    if instrument.distributor:
        rest += "; " + _("distributor %(nume)s, %(email)s") % {
            "nume": instrument.distributor.name, "email": instrument.distributor.email,
        }
    return rest


def alerta_stoc():
    """Every M minutes: the instruments sold in the last M minutes that are down to STOC_SCAZUT or
    fewer, emailed to the product admins (the Administratori_produse group), with their
    distributor's contact, so they can order more before the page says "Unavailable".

    Only the ones sold in that time: an instrument is announced when a sale brings it low, not
    again every M minutes while it stays low. Returns the instruments announced."""
    de_la = timezone.now() - timedelta(minutes=settings.STOC_VERIFICARE_MINUTE)
    scazute = list(
        Instrument.objects.filter(stock__lte=settings.STOC_SCAZUT, order_items__order__placed_at__gte=de_la)
        .select_related("distributor").distinct().order_by("stock", "name")
    )
    if not scazute:
        return []
    admini = list(User.objects.filter(groups__name=PRODUSE, is_active=True).exclude(email=""))
    for admin in admini:
        with translation.override(admin.limba):  # each in their own language
            subiect = ngettext("Low stock: %(numar)s instrument", "Low stock: %(numar)s instruments", len(scazute)) % {
                "numar": len(scazute),
            }
            emailuri.trimite(admin.email, subiect, "admin", {
                "subiect": subiect,
                "paragrafe": [
                    _("These sold in the last %(minute)s and are down to %(prag)s or fewer. At 0 they show as "
                      "unavailable, and nobody can buy them.") % {
                        "minute": minute(settings.STOC_VERIFICARE_MINUTE), "prag": settings.STOC_SCAZUT,
                    },
                ],
                "detalii": [(i.name, _rest_in_stoc(i)) for i in scazute],
                "moment": timezone.localtime().strftime("%d.%m.%Y %H:%M"),
                "logo": False,
            })
    jurnal.info("Low stock announced to %s product admins: %s.", len(admini), ", ".join(i.name for i in scazute))
    return scazute


# ---------- task 3.3, ours: the weekly clean-up ----------

def curatenie():
    """Every Z2 at O2: deletes the invoices older than FACTURI_PASTRATE_ZILE from temporar-facturi
    (each one is in its email, and can be made again from its order), the folders left empty,
    and the expired sessions (one row per visitor, kept by Django after it expires).
    Returns (invoices deleted, sessions deleted)."""
    prag = timezone.now().timestamp() - settings.FACTURI_PASTRATE_ZILE * 24 * 3600
    dosar = Path(settings.FACTURI_DOSAR)
    facturi = 0
    if dosar.is_dir():
        for fisier in dosar.glob("*/factura-*.pdf"):
            if fisier.stat().st_mtime < prag:
                fisier.unlink()
                facturi += 1
        for subdosar in dosar.iterdir():
            if subdosar.is_dir() and not any(subdosar.iterdir()):
                subdosar.rmdir()
    sesiuni = Session.objects.filter(expire_date__lt=timezone.now()).delete()[0]
    jurnal.info("Clean-up: %s old invoices and %s expired sessions deleted.", facturi, sesiuni)
    return facturi, sesiuni


# ---------- task 4: the visits' archive ----------
# The archives are numbered: arhive-accesari/accesari-001.zip, accesari-002.zip ... The highest
# number is the current one, the one the next archiving adds to. Inside, each archiving is one
# JSON file, named after the moment it ran: accesari-2026-12-31_23-30-00.json. Its format is
# Django's own (serializers), so `python manage.py loaddata` can put those visits back.

def _arhive():
    return sorted(Path(settings.ARHIVA_DOSAR).glob("accesari-[0-9][0-9][0-9].zip"))


def arhiva_curenta():
    """The zip the next archiving adds to: the highest number, or accesari-001.zip at first."""
    arhive = _arhive()
    return arhive[-1] if arhive else Path(settings.ARHIVA_DOSAR) / "accesari-001.zip"


def arhiveaza_accesari():
    """On the last (or second-to-last) day of the month: the visits older than V days go into the
    current zip, as one JSON file, and are deleted from the table. If the zip is now past D
    kilobytes, the next one (number + 1) is made, empty: it's the current one from now on.
    Returns (visits archived, the zip they went into)."""
    prag = timezone.now() - timedelta(days=settings.ACCESARI_ARHIVATE_DUPA_ZILE)
    vechi = Accesare.objects.filter(data__lt=prag).order_by("id")
    cate = vechi.count()
    if not cate:
        return 0, None
    Path(settings.ARHIVA_DOSAR).mkdir(parents=True, exist_ok=True)
    arhiva = arhiva_curenta()
    moment = timezone.localtime()
    nume = f"accesari-{moment:%Y-%m-%d_%H-%M-%S}.json"
    with transaction.atomic():
        iduri = list(vechi.values_list("id", flat=True))
        json = serializers.serialize("json", Accesare.objects.filter(id__in=iduri), indent=1)
        # "a": adds to the zip, or makes it if it isn't there yet
        with zipfile.ZipFile(arhiva, "a", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(nume, json)
        Accesare.objects.filter(id__in=iduri).delete()
    if arhiva.stat().st_size > settings.ARHIVA_MAX_KB * 1024:
        urmatoarea = arhiva.with_name(f"accesari-{int(arhiva.stem.split('-')[1]) + 1:03d}.zip")
        zipfile.ZipFile(urmatoarea, "w").close()  # an empty zip: the next current one
        jurnal.info("The archive %s is past %s KB: the next ones go into %s.", arhiva.name, settings.ARHIVA_MAX_KB, urmatoarea.name)
    jurnal.info("Archived %s visits older than %s days into %s (%s).", cate, settings.ACCESARI_ARHIVATE_DUPA_ZILE, arhiva.name, nume)
    return cate, arhiva


# ---------- task 5: the accounts missing important details ----------

# The details of DATE_IMPORTANTE, as the messages name them, and how to tell one is missing
DETALII_IMPORTANTE = {
    "phone": (gettext_lazy("phone number"), lambda u: not u.phone),
    "adresa": (gettext_lazy("delivery address"), lambda u: not u.addresses.exists()),
}


def date_importante_lipsa(utilizator):
    """The names of the important details this account hasn't filled in: ["phone number", ...]."""
    return [str(nume) for camp, (nume, lipseste) in DETALII_IMPORTANTE.items()
            if camp in settings.DATE_IMPORTANTE and lipseste(utilizator)]


def marcheaza_date_lipsa():
    """Every day: looks at every account. One still missing an important detail is flagged
    (date_lipsa_de_aratat), at most once every NZL days, counted from its last notice, or from
    its sign-up if it never had one; the next page it opens shows the message, once
    (middleware.DateLipsaMiddleware). One that has them all is unflagged. Returns how many were flagged."""
    acum = timezone.now()
    interval = timedelta(days=settings.DATE_LIPSA_LA_ZILE)
    marcate = 0
    for utilizator in User.objects.filter(is_active=True).prefetch_related("addresses"):
        if not date_importante_lipsa(utilizator):
            if utilizator.date_lipsa_de_aratat:
                User.objects.filter(pk=utilizator.pk).update(date_lipsa_de_aratat=False)
            continue
        de_la = utilizator.date_lipsa_anuntate_la or utilizator.date_joined
        if acum - de_la >= interval:
            # update(), not save(): only these two columns, without touching what the user is changing
            User.objects.filter(pk=utilizator.pk).update(date_lipsa_de_aratat=True, date_lipsa_anuntate_la=acum)
            marcate += 1
    jurnal.info("Missing details: %s accounts flagged.", marcate)
    return marcate


# ---------- lab 11, task 2: the rating requests ----------

def cere_nota(utilizator_id, instrument_id):
    """Every month after a purchase (note.py): the email asking the account to rate the
    instrument, with five numbered stars, each a link to /nota/<key>?nota=<its number>.

    The task ends (schedule.CancelJob takes it off the planner) once there's nothing to ask: the
    instrument was rated, its orders were all cancelled or refunded, or the account is gone.
    Returns True if the email went."""
    if Nota.objects.filter(utilizator_id=utilizator_id, instrument_id=instrument_id).exists():
        return schedule.CancelJob
    if not note.cumparaturi(utilizator_id, instrument_id).exists():
        return schedule.CancelJob
    utilizator = User.objects.filter(pk=utilizator_id, is_active=True).first()
    instrument = Instrument.objects.filter(pk=instrument_id).select_related("category").first()
    if utilizator is None or instrument is None:
        return schedule.CancelJob
    if utilizator.blocat or not utilizator.email:
        return False  # not now; next month, if that changes
    baza = emailuri.adresa_completa(f"/nota/{note.cheie(utilizator_id, instrument_id)}")
    cumparat = note.cumparaturi(utilizator_id, instrument_id).order_by("order__confirmed_at").first().order.confirmed_at
    with translation.override(utilizator.limba):
        trimis = emailuri.trimite(
            utilizator.email, _("How is your %(instrument)s? Rate it in one click") % {"instrument": instrument.name}, "nota", {
                "utilizator": utilizator,
                "instrument": _instrument_pentru_email(instrument),
                "cumparat": timezone.localtime(cumparat),
                "stele": [(n, f"{baza}?nota={n}") for n in range(1, 6)],
            },
        )
    if trimis:
        jurnal.info("Asked %s to rate %s.", utilizator.username, instrument.name)
    return trimis


def cere_note_acum():
    """For the presentation (programare --acum note): every rating request there is, now, instead
    of on its day of the month. Returns how many emails went."""
    return sum(cere_nota(u, i) is True for u, i, moment in note.cumparari_fara_nota())
