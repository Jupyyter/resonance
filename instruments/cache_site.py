"""Lab 11: what the site keeps in its cache, and when it's thrown away.

The cache is a database table (settings.CACHES: DatabaseCache, made once with
`python manage.py createcachetable`): a key, a value (pickled) and when it expires. Reading a key
is one small query, by its primary key; that's what replaces the bigger ones below.

Task 1:
- the menu's categories and the staff's submenu: template fragments ({% cache %} in meniu.html),
  deleted here when what they show changes (signals in semnale.py);
- the profile page: the whole page, for 5 days (pagina_profil, a view decorator around
  cache_page), one copy per account and browser (Vary: Cookie), deleted when the account changes;
- how many instruments per page each visitor chose on the listings (per_pagina_*).
Task 5: the instrument of the day (produsul_zilei), until midnight.
"""
import logging
from datetime import datetime, time, timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db import DatabaseError
from django.core.cache.utils import make_template_fragment_key
from django.utils import timezone
from django.utils.cache import get_cache_key
from django.views.decorators.cache import cache_page
from django.views.decorators.vary import vary_on_cookie

LIMBI = [cod for cod, nume in settings.LANGUAGES]
jurnal = logging.getLogger(__name__)


def fara_tabel_nu_e_grav(functie):
    """For the functions that delete entries: before `createcachetable` there's no table, so
    nothing is cached and there's nothing to delete. `migrate` changes groups and permissions
    (signals that land here) before the table may exist; it mustn't stop for that."""

    @wraps(functie)
    def sigur(*args, **kwargs):
        try:
            return functie(*args, **kwargs)
        except DatabaseError:
            jurnal.warning("The cache table isn't there yet (python manage.py createcachetable); nothing to delete.")

    return sigur


# ---------- the menu (meniu.html) ----------
# {% cache %} keeps the HTML between its tags under a key made of the fragment's name and its
# "vary on" values: here, whether the entry is the page's current one (it's marked), and the
# language. Its categories' QuerySet is lazy (context_processors.meniu): while the fragment is in
# the cache, the template never loops over it, so its query never runs.

def chei_meniu_categorii():
    return [make_template_fragment_key("meniu_categorii", [activ, limba]) for activ in (True, False) for limba in LIMBI]


def chei_meniu_staff(utilizator_id):
    return [make_template_fragment_key("meniu_staff", [utilizator_id, activ, limba])
            for activ in (True, False) for limba in LIMBI]


@fara_tabel_nu_e_grav
def sterge_meniu_categorii():
    """A category or an instrument changed: the menu's categories are built again at the next page."""
    cache.delete_many(chei_meniu_categorii())


@fara_tabel_nu_e_grav
def sterge_meniu_staff(*utilizatori_id):
    """These accounts' groups or permissions changed: their Site submenu is built again."""
    cache.delete_many([cheie for pk in utilizatori_id for cheie in chei_meniu_staff(pk)])


# ---------- the profile page (views_conturi.profil) ----------

def _prefix_profil(request):
    """What the cached page depends on, besides the account and its cookies (Vary: Cookie) and the
    language (Django adds it to the key by itself): the IP the footer shows, and the customer
    service line, which changes when the department opens and closes (task 4). A different value
    makes a different key, so the page is never shown with an old one."""
    from .relatii_clienti import stare

    return f"profil.{request.user.pk}.{getattr(request, 'ip_client', '')}.{stare()['cheie']}"


def _cheia_listei(utilizator_id):
    return f"profil-chei.{utilizator_id}"


def pagina_profil(view):
    """The profile page, kept whole in the cache for settings.CACHE_PROFIL_SECUNDE (5 days):
    Django's cache_page, with Vary: Cookie (vary_on_cookie), so each account (each session
    cookie) has its own copy, and nobody gets someone else's profile.

    Not cached: a page with messages to show (they'd be shown again from the cache at every visit,
    and kept there for 5 days), and anything but a GET by a logged-in account.

    Each copy's key is remembered (profil-chei.<id>), so sterge_profil() can delete them all when
    the account changes. Browsers are told to ask again every time (no-cache): the copy is the
    server's, and the page must change as soon as the account does."""

    @wraps(view)
    def cu_cache(request, *args, **kwargs):
        if request.method not in ("GET", "HEAD") or not request.user.is_authenticated or len(messages.get_messages(request)):
            request.din_cache = False
            return view(request, *args, **kwargs)
        prefix = _prefix_profil(request)
        raspuns = cache_page(settings.CACHE_PROFIL_SECUNDE, key_prefix=prefix)(vary_on_cookie(view))(request, *args, **kwargs)
        # True only when the page was made now (not found in the cache): its key goes on the list
        if getattr(request, "_cache_update_cache", False) and raspuns.status_code == 200:
            cheie = get_cache_key(request, prefix, "GET", cache=cache)
            if cheie:
                lista = cache.get(_cheia_listei(request.user.pk), [])
                if cheie not in lista:
                    cache.set(_cheia_listei(request.user.pk), [*lista, cheie][-20:], settings.CACHE_PROFIL_SECUNDE)
        raspuns.headers["Cache-Control"] = "private, no-cache"
        raspuns.headers.pop("Expires", None)
        request.din_cache = getattr(request, "_cache_update_cache", True) is False  # for the tests and /log
        return raspuns

    return cu_cache


@fara_tabel_nu_e_grav
def sterge_profil(utilizator_id):
    """The account, its profile or its addresses changed: its cached profile pages are deleted."""
    lista = cache.get(_cheia_listei(utilizator_id))
    if lista:
        cache.delete_many(lista)
    cache.delete(_cheia_listei(utilizator_id))


# ---------- how many instruments per page (views._listare) ----------

def _cheie_per_pagina(request, creeaza=False):
    """One per account (the same on every device it logs in from), or per visitor's session."""
    if request.user.is_authenticated:
        return f"per-pagina.cont.{request.user.pk}"
    if not request.session.session_key:
        if not creeaza:
            return None
        request.session.save()  # a visitor without a session yet gets one, to have a key
    return f"per-pagina.sesiune.{request.session.session_key}"


def per_pagina_din_cache(request):
    cheie = _cheie_per_pagina(request)
    return cache.get(cheie) if cheie else None


def salveaza_per_pagina(request, numar):
    """Kept for settings.CACHE_PER_PAGINA_SECUNDE; written only when it changes."""
    cheie = _cheie_per_pagina(request, creeaza=True)
    if cache.get(cheie) != numar:
        cache.set(cheie, numar, settings.CACHE_PER_PAGINA_SECUNDE)


# ---------- task 5: the instrument of the day ----------

def secunde_pana_la_miezul_noptii(acum=None):
    """How long until the day ends, in the shop's time zone: the cache entry's life."""
    acum = acum or timezone.localtime()
    miezul_noptii = timezone.make_aware(datetime.combine(acum.date() + timedelta(days=1), time.min), acum.tzinfo)
    return max(1, int((miezul_noptii - acum).total_seconds()))


def produsul_zilei():
    """Today's instrument of the day: drawn at random from those in stock by the first page that
    asks for it today, then read from the cache until midnight, when its entry expires and the
    next day's first page draws another. None when nothing is in stock.

    cache.add() sets the key only if it isn't there: two pages asking at the same moment both draw,
    and the one that comes second takes the first one's."""
    from .models import Instrument

    cheie = f"produsul-zilei.{timezone.localdate().isoformat()}"
    instrumente = Instrument.objects.select_related("category", "brand")
    ales = cache.get(cheie)
    instrument = instrumente.filter(pk=ales).first() if ales else None
    if instrument is None:  # none yet today, or it left the shop since
        instrument = instrumente.filter(stock__gt=0).order_by("?").first()
        if instrument is None:
            return None
        if not cache.add(cheie, instrument.pk, secunde_pana_la_miezul_noptii()):
            if ales is None:  # someone else drew first: theirs
                instrument = instrumente.filter(pk=cache.get(cheie)).first() or instrument
            else:  # the old one is gone: this one replaces it
                cache.set(cheie, instrument.pk, secunde_pana_la_miezul_noptii())
    return instrument
