"""Context processors: functions whose result is added to the context of EVERY template.

Django calls each one listed in settings.TEMPLATES[...]["OPTIONS"]["context_processors"] when it
renders a template with a request (render() does), and merges the dicts they return. That's how
the footer in baza.html can show the company's details without every view passing them.
"""
from django.conf import settings
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import SimpleLazyObject
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from . import monede, versiuni
from .emailuri import firma as detalii_firma
from .grupuri import administreaza_site
from .models import Category

# Which top-level menu entry each page belongs to, so the menu can mark where the visitor is.
SECTIUNI_MENIU = {
    "index": "acasa",
    "produse": "categorii",
    "produs": "categorii",
    "categorie": "categorii",
    "services": "servicii",
    "despre": "despre",
    "istoric": "despre",
    "faq": "despre",
    "contact": "contact",
    "cos_virtual": "cos",
    "cos_comanda": "cos",
    "comenzi": "cont",
    "comanda": "cont",
    "info": "site",
    "log": "site",
    "accesare": "site",
    "adauga_instrument": "site",
    "promotii": "site",
    "mesaje": "site",
    "mesaje_departament": "site",
    "login": "cont",
    "inregistrare": "inregistrare",
    "profil": "cont",
    "date_cont": "cont",
    "adresa": "cont",  # an address sent with errors shows "Your details" again
    "adresa_noua": "cont",
    "parola": "cont",
    "parola_uitata": "cont",
    "parola_uitata_trimis": "cont",
    "parola_noua": "cont",
}


# Lab 11, task 8: settings.COMPANY_INFO's opening hours, marked so makemessages puts them in the .po
# file (gettext_noop marks a string without translating it here; emailuri.firma() translates it, for
# the pages and the emails)
gettext_noop("Monday to Saturday, 10:00 to 19:00")


def companie(request):
    """The company's details from settings.COMPANY_INFO ({{ companie.name }} etc.)
    and the copyright line built from them ({{ copyright }})."""
    firma = detalii_firma()  # lab 11, task 8: the opening hours in the page's language
    an_curent = timezone.localdate().year
    ani = f"{firma['founded']}–{an_curent}" if an_curent > firma["founded"] else str(an_curent)
    return {
        "companie": firma,
        "copyright": _("© %(ani)s %(nume)s. All rights reserved.") % {"ani": ani, "nume": firma["name"]},
        "zile_retur": settings.RETURN_DAYS,  # the strip above the menu says how long a return may take
    }


def versiune(request):
    """{{ laborator }}: True on the site's lab version (versiuni.py), for what only that one has."""
    return {"laborator": versiuni.laborator(request)}


def bani(request):
    """The page's currency (monede.py): its code, for the cart's script and the price filters, its
    symbol, for a label, and the exchange rate. As text: in Romanian, {{ 5.09 }} would be 5,09."""
    return {"moneda": monede.moneda_paginii(), "simbol_moneda": monede.simbol(), "curs_eur": str(settings.CURS_EUR)}


def meniu(request):
    """For the menu: the entry to mark as current ({{ sectiune_activa }}) and the categories
    of the Categories submenu ({{ categorii_meniu }}).

    The categories come from the database, so a new one appears in the menu by itself. Only
    those with at least one instrument: Count() adds a column with each one's number of
    instruments, and filter() keeps the rows where it's over 0. A QuerySet is lazy: the query
    only runs if a template actually loops over it (the admin's pages never do, and since lab 11
    the menu doesn't either while its fragment is in the cache).
    """
    potrivire = getattr(request, "resolver_match", None)
    utilizator = getattr(request, "user", None)
    sectiune = SECTIUNI_MENIU.get(potrivire.url_name) if potrivire else None
    return {
        "sectiune_activa": sectiune,
        # lab 11, task 1: the menu's cached fragments differ only in these (meniu.html, cache_site.py)
        "meniu_categorii_activ": sectiune == "categorii",
        "meniu_site_activ": sectiune == "site",
        "cache_meniu_secunde": settings.CACHE_MENIU_SECUNDE,
        # lab 8: worked out only if a template uses them (SimpleLazyObject), and not for visitors
        "pagini_staff": SimpleLazyObject(lambda: pagini_staff(utilizator)),
        "vede_jurnalul": SimpleLazyObject(lambda: bool(utilizator) and administreaza_site(utilizator)),
        # order_by again: Django leaves out the model's Meta.ordering in queries that group rows (Count)
        "categorii_meniu": Category.objects.annotate(numar=Count("instruments"))
        .filter(numar__gt=0)
        .order_by("display_order", "name"),
    }


def relatii_clienti(request):
    """Lab 11, task 4: the customer service department's state, for the footer of every page
    ({{ relatii_clienti.text }}). Worked out only when a template uses it, from the hours in
    instruments/date/relatii_clienti.json (relatii_clienti.py)."""
    from .relatii_clienti import stare

    return {"relatii_clienti": SimpleLazyObject(stare)}


def pagini_staff(utilizator):
    """Lab 8: the staff's pages this account may open, as (name, address), for the menu's Site entry.
    Each link shows only to those its page lets in: /info and /log to Administratori_site, adding an
    instrument to whoever may add instruments (Administratori_produse), and so on."""
    if utilizator is None or not utilizator.is_authenticated:
        return []
    pagini = []
    if administreaza_site(utilizator):
        pagini += [(_("Server info"), reverse("instruments:info")), (_("Visit log"), reverse("instruments:log"))]
    if utilizator.has_perm("instruments.add_instrument"):
        pagini.append((_("Add an instrument"), reverse("instruments:adauga_instrument")))
    if utilizator.has_perm("instruments.add_promotie"):
        pagini.append((_("Promotions"), reverse("instruments:promotii")))
    if utilizator.is_staff:
        pagini += [(_("Contact messages"), reverse("instruments:mesaje")), (_("Admin"), reverse("admin:index"))]
    return pagini
