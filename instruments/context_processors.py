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

from .cos import Cos
from .grupuri import administreaza_site
from .models import Category

# Which top-level menu entry each page belongs to, so the menu can mark where the visitor is.
SECTIUNI_MENIU = {
    "index": "acasa",
    "produse": "categorii",
    "produs": "categorii",
    "categorie": "categorii",
    "services": "despre",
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


def companie(request):
    """The company's details from settings.COMPANY_INFO ({{ companie.name }} etc.)
    and the copyright line built from them ({{ copyright }})."""
    firma = settings.COMPANY_INFO
    an_curent = timezone.localdate().year
    ani = f"{firma['founded']}–{an_curent}" if an_curent > firma["founded"] else str(an_curent)
    return {
        "companie": firma,
        "copyright": f"© {ani} {firma['name']}. All rights reserved.",
    }


def meniu(request):
    """For the menu: the entry to mark as current ({{ sectiune_activa }}) and the categories
    of the Categories submenu ({{ categorii_meniu }}).

    The categories come from the database, so a new one appears in the menu by itself. Only
    those with at least one instrument: Count() adds a column with each one's number of
    instruments, and filter() keeps the rows where it's over 0. A QuerySet is lazy: the query
    only runs if a template actually loops over it (the admin's pages never do).
    """
    potrivire = getattr(request, "resolver_match", None)
    utilizator = getattr(request, "user", None)
    return {
        "sectiune_activa": SECTIUNI_MENIU.get(potrivire.url_name) if potrivire else None,
        # lab 8: worked out only if a template uses them (SimpleLazyObject), and not for visitors
        "pagini_staff": SimpleLazyObject(lambda: pagini_staff(utilizator)),
        "vede_jurnalul": SimpleLazyObject(lambda: bool(utilizator) and administreaza_site(utilizator)),
        # order_by again: Django leaves out the model's Meta.ordering in queries that group rows (Count)
        "categorii_meniu": Category.objects.annotate(numar=Count("instruments"))
        .filter(numar__gt=0)
        .order_by("display_order", "name"),
    }


def pagini_staff(utilizator):
    """Lab 8: the staff's pages this account may open, as (name, address), for the menu's Site entry.
    Each link shows only to those its page lets in: /info and /log to Administratori_site, adding an
    instrument to whoever may add instruments (Administratori_produse), and so on."""
    if utilizator is None or not utilizator.is_authenticated:
        return []
    pagini = []
    if administreaza_site(utilizator):
        pagini += [("Server info", reverse("instruments:info")), ("Visit log", reverse("instruments:log"))]
    if utilizator.has_perm("instruments.add_instrument"):
        pagini.append(("Add an instrument", reverse("instruments:adauga_instrument")))
    if utilizator.has_perm("instruments.add_promotie"):
        pagini.append(("Promotions", reverse("instruments:promotii")))
    if utilizator.is_staff:
        pagini += [("Contact messages", reverse("instruments:mesaje")), ("Admin", reverse("admin:index"))]
    return pagini


def cos(request):
    """How many instruments are in the cart, for the number next to "Cart" in the menu
    ({{ numar_cos }}). Read from the session only: no database query on every page."""
    return {"numar_cos": len(Cos(request)) if hasattr(request, "session") else 0}
