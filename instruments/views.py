import logging
from collections import Counter
from datetime import date
from decimal import Decimal
from functools import wraps
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Avg, Case, Count, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.http import urlencode
from django.utils.translation import get_language, gettext_lazy, ngettext
from django.utils.translation import gettext as _

from . import accesari as jurnal
from . import cache_site, livrare, monede, promotii
from . import contact as mesaje_contact
from .accesari import COLOANE, cate_accesari, cati_parametri
from .forms import PER_PAGINA, ContactForm, FiltruInstrumenteForm, InstrumentForm, genereaza_cod
from .grupuri import administreaza_site
from .interzis import raspuns_403
from .models import Accesare, Brand, Category, Department, Instrument, MessageType
from .vocabular import cuvant

# gettext_lazy: translated when it's shown, in the page's language (lab 11, task 8)
DESCRIERE = gettext_lazy(
    "Resonance is an online shop for musical instruments: electric and acoustic guitars, basses, "
    "keyboards and synthesizers, drums and studio gear. Every product has its own page with full "
    "specifications and an interactive 3D model you can rotate and zoom, and you can hear how the "
    "instrument sounds right in the browser. Visitors can browse by category, filter and sort by "
    "brand, price and specifications, and order online, while the shop's staff "
    "manage products, stock and orders from an administration panel."
)
# lab 11, task 8: the city each language's time zone is named after on the home page
ORASE = {"Europe/London": gettext_lazy("London"), "Europe/Bucharest": gettext_lazy("Bucharest")}

# The site's log (lab 7, task 4; settings.LOGGING). "jurnal" above is the visit log of lab 1, and
# "log" is the /log page's view.
jurnal_site = logging.getLogger(__name__)

# Every view below gets its visit already recorded, as request.accesare (AccesariMiddleware).
# render() fills a template with a context dict and returns the HttpResponse. The context
# processors in settings add more to every template: companie, sectiune_activa, request ...


def index(request):
    """The home page. Lab 11, task 8: in English or Romanian; the local time is the language's
    country's, London or Bucharest (settings.FUSURI_ORARE), with its time zone."""
    fus = ZoneInfo(settings.FUSURI_ORARE.get(get_language(), settings.TIME_ZONE))
    # What the page shows off: the newest instrument that can be bought and has a picture, large at
    # the top, and the four after it as "New in the shop".
    are_poza = ~Q(image="") & Q(image__isnull=False)  # the column is "" or NULL when there's no picture
    cu_poza = _instrumente().filter(are_poza)
    vedeta = cu_poza.filter(stock__gt=0).first()  # newest first is the model's own order
    noutati = list((cu_poza.exclude(pk=vedeta.pk) if vedeta else cu_poza)[:4])
    # Each category's tile has a picture from the category: its dearest instrument, and not one of
    # those already on the page, while it has another. One query for all of them (Subquery).
    din_categorie = Instrument.objects.filter(are_poza, category=OuterRef("pk")).order_by("-price")
    deja = [i.pk for i in noutati] + ([vedeta.pk] if vedeta else [])
    categorii = Category.objects.annotate(
        numar=Count("instruments"),
        poza=Coalesce(Subquery(din_categorie.exclude(pk__in=deja).values("image")[:1]), Subquery(din_categorie.values("image")[:1])),
    ).order_by("display_order", "name")
    return render(request, "instruments/index.html", {
        "descriere": DESCRIERE,
        "categorii": categorii,
        "vedeta": vedeta,
        # two close-ups of it (its body and its headstock, in the sample gallery), for "Look and listen"
        "vedeta_poze": list(vedeta.pictures.all()[1:3]) if vedeta else [],
        "noutati": noutati,
        "branduri": Brand.objects.annotate(numar=Count("instruments")).filter(numar__gt=0).order_by("name"),
        "acum": timezone.now(),  # index.html shows it in `fus`, with {% timezone %}
        "fus": fus.key,
        "oras": ORASE.get(fus.key, fus.key),
        "zile_retur": settings.RETURN_DAYS,
    })


def doar_administratori_site(view):
    """Lab 8: /info, /log and a visit's page are for the group Administratori_site only (grupuri.py).
    Anyone else, logged in or not, gets the 403 page."""

    @wraps(view)
    def verificat(request, *args, **kwargs):
        if not administreaza_site(request.user):
            return raspuns_403(request, mesaj_personalizat=_("Only the site's administrators can see this page."))
        return view(request, *args, **kwargs)

    return verificat


@doar_administratori_site
def info(request):
    ce = request.GET.get("data", "")  # /info?data=zi or /info?data=timp
    return render(request, "instruments/info.html", {"sectiune_data": request.accesare.calculeaza_data(ce)})


def despre(request):
    return render(request, "instruments/despre.html")


def istoric(request):
    return render(request, "instruments/istoric.html")


def services(request):
    return render(request, "instruments/services.html")


def faq(request):
    return render(request, "instruments/faq.html", {
        "zile_retur": settings.RETURN_DAYS,
        "comanzi_pana_la": f"{livrare.PRELUARE - livrare.ORE_ATELIER}:00",  # and it leaves the same day
        "ore_ridicare": livrare.ORE_RIDICARE,
    })




# ---------- The shop's listings (labs 4 and 5) ----------

# ?by=... in the address → the field it sorts by. Only these, so nobody can sort by any column.
SORTARI = {"name": "name", "price": "price", "date": "date_added", "stock": "stock"}
COLOANE_IMPLICITE = 3


def _adresa(request, **schimbari):
    """The current address's query string with some parameters changed: a value of None removes
    the parameter, a list sets it several times (?tag=a&tag=b). Every other parameter stays."""
    parametri = request.GET.copy()
    for nume, valoare in schimbari.items():
        if valoare is None:
            parametri.pop(nume, None)
        elif isinstance(valoare, list):
            parametri.setlist(nume, valoare)
        else:
            parametri[nume] = valoare
    text = parametri.urlencode()
    return "?" + text if text else request.path


def _curata_adresa(request, categorie):
    """Tidies the address a submitted filter form produced, and redirects to the tidy one.

    A form sends every field, also the empty ones (?nume=&pret_min=&...), plus two hidden helpers.
    This drops what means nothing, and acts on the rest:
    - resetat: the Reset button. Every filter goes, with an info message.
    - categorie on a category page: it must be that category. Anything else means it was edited
      in the browser: an error message, and the page's own category stays.
    - per_pagina_anterior and pagina_curenta: if the number per page changed while on page 2 or
      later, the same page number now holds other instruments, so a warning says so.
    - moneda: the currency of the two prices, always next to them, and only there.
    Returns the redirect, or None when the address is already tidy. Messages survive the redirect:
    the messages framework keeps them until a page shows them.
    """
    parametri = request.GET.copy()
    if "resetat" in parametri:
        messages.info(request, (
            _("Filters cleared: showing every instrument in %(categorie)s.") % {"categorie": categorie.nume_local}
            if categorie else _("Filters cleared: showing every instrument.")
        ))
        return redirect(request.path)

    schimbat = False
    if categorie and "categorie" in parametri:
        trimisa = parametri.pop("categorie")[-1]
        schimbat = True
        if trimisa != categorie.name:
            messages.error(
                request,
                _("The category can't be changed on this page. Still showing %(categorie)s; "
                  "for other categories, use Products in the menu.") % {"categorie": categorie.nume_local},
            )

    anterior, curenta = parametri.pop("per_pagina_anterior", [""])[-1], parametri.pop("pagina_curenta", [""])[-1]
    if anterior or curenta:
        schimbat = True
        acum = parametri.get("per_pagina") or str(settings.PROD_PER_PAG)
        if anterior and acum != anterior and curenta.isdigit() and int(curenta) > 1:
            parametri["page"] = curenta  # stay on the same page number, as the warning says
            messages.warning(
                request,
                _("Now showing %(acum)s instruments per page instead of %(inainte)s. On page %(pagina)s, you may have "
                  "skipped some instruments, or see again some you've already seen.")
                % {"acum": acum, "inainte": anterior, "pagina": curenta},
            )

    if parametri.get("by") == "":  # "Newest first": the order (sort) means nothing then
        parametri.pop("sort", None)
    for nume in list(parametri):
        valori = [v for v in parametri.getlist(nume) if v != ""]
        implicita = {"per_pagina": str(settings.PROD_PER_PAG), "coloane": str(COLOANE_IMPLICITE)}.get(nume)
        if implicita and valori == [implicita]:
            valori = []
        if valori != parametri.getlist(nume):
            schimbat = True
            if valori:
                parametri.setlist(nume, valori)
            else:
                del parametri[nume]
    if "pret_min" in parametri or "pret_max" in parametri:
        if parametri.get("moneda") not in monede.SIMBOLURI:
            parametri["moneda"] = monede.moneda_paginii()  # typed by hand, without it: this page's
            schimbat = True
    elif "moneda" in parametri:
        del parametri["moneda"]
        schimbat = True
    if not schimbat:
        return None
    return redirect(request.path + ("?" + parametri.urlencode() if parametri else ""))


def _preturi_in_moneda_paginii(date_form):
    """The price filters, in this page's currency. The address says which one they were typed in
    (?pret_max=500&moneda=eur), so after switching the site's language, or through a link from
    someone who has it in the other one, the same instruments pass. Into lei, they're rounded to a
    whole number, like the prices people type."""
    din = date_form.get("moneda")
    if din in (None, monede.moneda_paginii()):
        return
    for camp in ("pret_min", "pret_max"):
        try:
            lei = monede.in_lei(Decimal(date_form.get(camp) or "x"), din)
            date_form[camp] = str(round(lei) if din == monede.EURO else monede.in_moneda(lei))
        except (ArithmeticError, ValueError):
            pass  # empty, or not a number: the form says what's wrong with it


def _numara_taguri(qs):
    """How many instruments have each tag. values_list("tags", flat=True) reads only that column."""
    return Counter(tag for taguri in qs.values_list("tags", flat=True) for tag in taguri)


def _in_descriere(text):
    """The text, in the description the page shows: on the pages in Romanian, the Romanian one, or
    the English one of an instrument that has no other (Instrument.descriere_locala)."""
    if get_language() == "ro":
        return Q(description_ro__icontains=text) | Q(description_ro="", description__icontains=text)
    return Q(description__icontains=text)


def _filtreaza(instrumente, date, categorie):
    """The QuerySet with the form's valid filters applied, and the names of those filters."""
    stoc_min = settings.STOC_MIN
    # the price each card shows, in the page's currency: the one typed in the filters is compared with it
    instrumente = instrumente.annotate(pret_aratat=monede.pret_in_sql())
    reguli = {
        "nume": lambda v: Q(name__icontains=v),
        "descriere": _in_descriere,
        "pret_min": lambda v: Q(pret_aratat__gte=v),
        "pret_max": lambda v: Q(pret_aratat__lte=v),
        "brand": lambda v: Q(brand=v),
        "distribuitor": lambda v: Q(distributor=v),
        "serviciu": lambda v: Q(services=v),
        "stare": lambda v: Q(condition=v),
        "stoc": lambda v: {
            "disponibil": Q(stock__gte=stoc_min),
            "limitat": Q(stock__gt=0, stock__lt=stoc_min),
            "epuizat": Q(stock=0),
        }[v],
        "stangaci": lambda v: Q(left_handed=(v == "da")),
        "greutate_max": lambda v: Q(weight_kg__lte=v),
        "material": lambda v: Q(materials__contains=[v]),  # PostgreSQL: the array contains this value
        "adaugat_de_la": lambda v: Q(date_added__date__gte=v),
        "adaugat_pana_la": lambda v: Q(date_added__date__lte=v),
        "cu_imagine": lambda v: ~Q(image="") & Q(image__isnull=False),
        "cu_model_3d": lambda v: ~Q(model_3d=""),  # the column holds the file's path, "" when there's none
        "finisaj_3d": lambda v: Q(model_3d_variant=v),
        "credit_3d": lambda v: Q(model_3d_credit__icontains=v),
        "tag": lambda v: Q(tags__contains=v),  # all the ticked tags
    }
    if not categorie:
        reguli["categorie"] = lambda v: Q(category=v)
    aplicate = []
    for camp, regula in reguli.items():
        valoare = date.get(camp)
        if valoare not in (None, "", [], False):
            instrumente = instrumente.filter(regula(valoare))
            aplicate.append(camp)
    if "serviciu" in aplicate:
        instrumente = instrumente.distinct()  # the join on services could repeat an instrument
    return instrumente, aplicate


def _listare(request, instrumente, categorie=None):
    """The listing behind /produse and /categorii/<name>: filters, tags, sorting, pages.

    Both pages call it with their own starting QuerySet (all instruments, or one category's)
    and render the same template, so the rules live in one place.
    """
    # Lab 11, task 1: a number per page chosen in the form (it's in the address) goes into the
    # cache, before the address is tidied (which drops it when it's the default).
    cerut = request.GET.get("per_pagina", "")
    if cerut.isdecimal() and int(cerut) in PER_PAGINA:
        cache_site.salveaza_per_pagina(request, int(cerut))

    raspuns = _curata_adresa(request, categorie)
    if raspuns:
        return raspuns

    toate = instrumente
    taguri_pagina = _numara_taguri(toate)
    materiale = sorted({m for lista in toate.values_list("materials", flat=True) for m in lista}, key=lambda m: cuvant(m, "material"))
    # the finishes the page's 3D models are shown in; distinct(): each once, from the database
    finisaje = toate.exclude(model_3d_variant="").order_by("model_3d_variant").values_list("model_3d_variant", flat=True).distinct()
    date_form = request.GET.copy()
    # A form filled in from the address shows what the address says, not the fields' initial values,
    # so the defaults the tidy address leaves out are put back; otherwise a <select> with nothing
    # chosen would show its first option (1 column) while the page shows 3.
    # Lab 11, task 1: an address without per_pagina gets the number this visitor chose last, from
    # the cache; both the form and the pages below use it.
    if "per_pagina" not in date_form:
        din_cache = cache_site.per_pagina_din_cache(request)
        date_form["per_pagina"] = str(din_cache if din_cache in PER_PAGINA else settings.PROD_PER_PAG)
    date_form.setdefault("coloane", str(COLOANE_IMPLICITE))
    _preturi_in_moneda_paginii(date_form)
    if categorie:
        # the address doesn't carry the category (the page's own address says it), but the
        # hidden field must, so the form is filled in with it
        date_form["categorie"] = categorie.name
    form = FiltruInstrumenteForm(
        date_form,
        categorie=categorie,
        taguri=sorted(taguri_pagina, key=lambda t: (-taguri_pagina[t], cuvant(t, "tag"))),
        materiale=materiale,
        finisaje=finisaje,
    )
    form.is_valid()  # fills form.cleaned_data with the fields that passed, form.errors with the rest
    date = form.cleaned_data
    if form.errors:
        messages.error(request, _("Some filters couldn't be used. The filters above say why, next to each one."))

    instrumente, aplicate = _filtreaza(toate, date, categorie)
    active = date.get("tag", [])
    if not date.get("by") and not request.GET.get("sort"):
        # newest first: ascending or descending means nothing, so the Order list is switched off
        # (and hidden); a list that's switched off isn't sent with the form either
        form.fields["sort"].widget.attrs["disabled"] = True

    # Sorting: ?by=price&sort=d. sort alone sorts by name; by alone sorts ascending.
    # Lab 10: whatever the order, the unavailable ones (stock 0) come last, in that same order
    # among themselves. epuizat is 0 for those in stock, 1 for the others, and sorts first.
    instrumente = instrumente.annotate(epuizat=Case(When(stock=0, then=Value(1)), default=Value(0)))
    dupa, sens = date.get("by") or None, date.get("sort") or None
    if dupa or sens:
        dupa, sens = dupa or "name", sens or "a"
        camp = SORTARI[dupa]
        # "id" as a tie-break: instruments with the same price keep a fixed order between pages
        instrumente = instrumente.order_by("epuizat", camp if sens == "a" else "-" + camp, "id")
    else:
        instrumente = instrumente.order_by("epuizat", "-date_added", "id")  # newest first

    # The tags window: always the same list (this page's tags, most common first), each with how
    # many of the instruments shown now have it, which is also how many would stay if you ticked it.
    acum = _numara_taguri(instrumente) if aplicate else taguri_pagina
    taguri_filtru = [(tag, acum.get(tag, 0), tag in active) for tag, eticheta in form.fields["tag"].choices]
    # The tags of the instruments that pass every filter except the tags: with them, the window's
    # script recounts as you tick, without asking the server ("Show 4 instruments").
    fara_taguri_aplicate = [c for c in aplicate if c != "tag"]
    if fara_taguri_aplicate:
        de_bifat = _filtreaza(toate, {**date, "tag": []}, categorie)[0]
    else:
        de_bifat = toate
    taguri_instrumente = list(de_bifat.values_list("tags", flat=True))

    # Pagination, on the sorted and filtered QuerySet. get_page() turns a missing, wrong or
    # too large ?page= into the first or last page instead of an error.
    per_pagina = date.get("per_pagina") or settings.PROD_PER_PAG
    paginator = Paginator(instrumente, per_pagina)
    pagina = paginator.get_page(request.GET.get("page"))

    if aplicate:
        etichete = ", ".join(str(form.fields[c].label).lower() for c in aplicate)
        # DEBUG (lab 7, task 4): what a listing was asked for, while following a filter that misbehaves
        jurnal_site.debug("Listing %s filtered by %s: %d of %d instruments.", request.path, etichete, paginator.count, toate.count())
        # only shown while developing (settings: MESSAGE_LEVEL is DEBUG when DEBUG is on)
        messages.debug(request, _("Filters applied: %(filtre)s. %(gasite)s of %(toate)s instruments match.") % {
            "filtre": etichete, "gasite": paginator.count, "toate": toate.count(),
        })
        if not paginator.count:
            messages.warning(request, _("No instruments match all these filters. Try a wider price range, or untick a tag."))

    # The links for tags on the cards. Clicking one adds it to the ticked ones and goes back to page 1.
    for instrument in pagina:
        instrument.linkuri_taguri = [
            (tag, _adresa(request, tag=active if tag in active else active + [tag], page=None), tag in active)
            for tag in instrument.tags
        ]
    taguri_active = [(tag, _adresa(request, tag=[t for t in active if t != tag], page=None)) for tag in active]

    context = {
        "categorie": categorie,
        "form": form,
        "pagina": pagina,
        "taguri_active": taguri_active,
        "fara_taguri": _adresa(request, tag=None, page=None),
        "taguri_filtru": taguri_filtru,
        "taguri_instrumente": taguri_instrumente,
        # "More filters" starts open when one of its fields has an error; its button counts the ones in use
        "detalii_deschise": any(c in form.errors for c in CAMPURI_DETALII),
        "numar_detalii": sum(c in aplicate for c in CAMPURI_DETALII),
        "numar_filtre": len(aplicate),
        "numar_filtre_fara_taguri": len(fara_taguri_aplicate),  # the phone's Filters button; Tags counts its own
        "per_pagina": per_pagina,
        "coloane": date.get("coloane") or COLOANE_IMPLICITE,
        "stoc_min": settings.STOC_MIN,
    }
    # The filters' JavaScript asks for only the part of the page that changes (header X-Partial).
    # "produse.html#vitrina" renders only the {% partialdef vitrina %} block of the template.
    if request.headers.get("X-Partial") == "vitrina":
        return render(request, "instruments/produse.html#vitrina", context)
    return render(request, "instruments/produse.html", context)


# The less used filters, under "More filters" below the search bar
CAMPURI_DETALII = ["descriere", "distribuitor", "serviciu", "stoc", "stangaci", "greutate_max", "material",
                   "adaugat_de_la", "adaugat_pana_la", "cu_imagine", "cu_model_3d", "finisaj_3d", "credit_3d"]


def _instrumente():
    # select_related: the category comes in the same query (a JOIN), not one query per card
    return Instrument.objects.select_related("category")


def produse(request):
    """/produse: every instrument, whatever its category."""
    return _listare(request, _instrumente())


def categorie(request, nume):
    """/categorii/<name>: one category's instruments, with the same filters, sorting and pages."""
    try:
        gasita = Category.objects.get(name=nume)
    except Category.DoesNotExist:
        return _negasit(request, _("No such category"), _("The shop has no category called “%(nume)s”.") % {"nume": nume})
    return _listare(request, _instrumente().filter(category=gasita), categorie=gasita)


def brand(request, id):
    """/branduri/<id>: a brand, and its instruments (the unavailable ones last, like the listing)."""
    try:
        gasit = Brand.objects.get(pk=id)
    except Brand.DoesNotExist:
        return _negasit(request, _("No such brand"), _("The shop has no brand number %(id)s.") % {"id": id})
    instrumente = list(
        _instrumente().filter(brand=gasit)
        .annotate(epuizat=Case(When(stock=0, then=Value(1)), default=Value(0)))
        .order_by("epuizat", "name")
    )
    for instrument in instrumente:
        # the cards' tags, like on the listing; from here each opens the full listing filtered by it
        instrument.linkuri_taguri = [(tag, adresa, False) for tag, adresa in _taguri_spre_lista(instrument)]
    return render(request, "instruments/brand.html", {"brand": gasit, "instrumente": instrumente})


def _taguri_spre_lista(instrument):
    """The instrument's tags, each with the address of the full listing filtered by it
    ("solid top" → /produse?tag=solid+top), for the pages that have no filters of their own."""
    return [(tag, reverse("instruments:produse") + "?" + urlencode({"tag": tag})) for tag in instrument.tags]


def produs(request, id):
    """/produse/<id>: one instrument, with all its details (the address get_absolute_url() gives)."""
    try:
        instrument = (
            Instrument.objects.select_related("category", "brand", "distributor")
            .prefetch_related("services", "recordings", "pictures")  # three more queries, instead of one per item
            .get(pk=id)
        )
    except Instrument.DoesNotExist:
        return _negasit(
            request,
            _("Instrument not found"),
            _("There's no instrument number %(id)s in the shop. It may have been sold and taken off the site.") % {"id": id},
        )
    if request.user.is_authenticated:
        promotii.inregistreaza_vizualizare(request.user, instrument)  # lab 7: each account's last N
    # order_by("?") lets the database pick them at random
    asemanatoare = (
        Instrument.objects.filter(category=instrument.category)
        .exclude(pk=instrument.pk)
        .order_by("?")[: settings.PRODUSE_ASEMANATOARE]
    )
    nota = instrument.note.aggregate(medie=Avg("valoare"), numar=Count("id"))  # lab 11, task 2
    # the gallery: the pictures after the main one (the page's styles show up to eight)
    poze = list(instrument.pictures.all())[:8]
    return render(request, "instruments/produs.html", {
        "instrument": instrument,
        "poze": poze,
        # more than one thing to look at (the 3D model, the main picture, the gallery's): they get
        # small pictures to pick from
        "mai_multe_vederi": bool(instrument.model_3d) + bool(instrument.image) + len(poze) > 1,
        "asemanatoare": asemanatoare,
        "nota_cumparatori": nota if nota["numar"] else None,
        "taguri": _taguri_spre_lista(instrument),
        "ajunge": None if instrument.out_of_stock else livrare.ar_ajunge(),
        "zile_retur": settings.RETURN_DAYS,
    })


def _negasit(request, titlu, text):
    """The error page for an instrument or category that doesn't exist, with the 404 status."""
    return render(request, "instruments/eroare.html", {"titlu": titlu, "text": text}, status=404)


def contact(request):
    """/contact: the contact form. A valid message is saved as a JSON file (contact.py), not in the database."""
    if request.method == "POST":
        # request.FILES: the uploaded images arrive apart from the text fields
        form = ContactForm(request.POST, request.FILES, utilizator=request.user)
        if form.is_valid():
            cale = mesaje_contact.salveaza(form.cleaned_data, request.ip_client)
            tip, departament = form.cleaned_data["tip_mesaj"], form.cleaned_data["departament"]
            zile = form.cleaned_data["minim_zile_asteptare"]
            messages.success(
                request,
                ngettext(
                    "Thank you, %(nume)s. Your %(tip)s went to %(departament)s; expect an answer within %(zile)s day.",
                    "Thank you, %(nume)s. Your %(tip)s went to %(departament)s; expect an answer within %(zile)s days.",
                    zile,
                ) % {"nume": form.cleaned_data["nume"], "tip": tip.nume_local.lower(),
                     "departament": departament.nume_local, "zile": zile},
            )
            messages.debug(request, _("Saved as %(fisier)s.") % {"fisier": cale.relative_to(mesaje_contact.DOSAR.parent)})
            # Post/Redirect/Get: after a POST, redirect, so reloading the page doesn't send it twice
            return redirect("instruments:contact")
        messages.error(request, _("The message wasn't sent. The notes next to the fields say what to change."))
    else:
        # logged in: what the account has is filled in and locked (forms.din_cont)
        form = ContactForm(initial={"cod_cerere": genereaza_cod()}, utilizator=request.user)
    return render(request, "instruments/contact.html", {"form": form, "departamente_pe_tip": form.departamente_pe_tip()})


# ---------- The saved contact messages (lab 5) ----------
# Only for staff: the messages hold personal details. staff_member_required sends anyone else
# to the admin's login page, and back here after logging in.


@staff_member_required
def mesaje_index(request):
    """/mesaje: every department, with its number of messages and links to this year and month."""
    mesaje_contact.pregateste_dosare()
    azi = timezone.localdate()
    departamente = [(d, mesaje_contact.numara(d.slug)) for d in Department.objects.all()]
    return render(request, "instruments/mesaje_index.html", {"departamente": departamente, "azi": azi})


def _text_camp(valoare):
    """A value from a message file as text: a list joined with commas, true/false as yes/no."""
    if isinstance(valoare, bool):
        return _("yes") if valoare else _("no")
    if isinstance(valoare, list):
        return ", ".join(map(str, valoare))
    return "" if valoare is None else str(valoare)


@staff_member_required
def mesaje(request, departament, an, luna=None, zi=None):
    """/mesaje/<department>/<year>[/<month>[/<day>]]: one department's messages from that date."""
    try:
        dep = Department.objects.get(slug=departament)
    except Department.DoesNotExist:
        raise Http404("No such department")
    try:
        date(an, luna or 1, zi or 1)  # a month 13 or a 31 February stops here
    except ValueError:
        return _negasit(request, _("No such date"), _("Check the year, month and day in the address."))

    gasite = mesaje_contact.citeste(dep.slug, an, luna, zi)
    inceput = date(an, luna or 1, zi or 1)
    # date_format, not strftime(): the month's name is in the page's language
    perioada = date_format(inceput, "j F Y") if zi else date_format(inceput, "F Y") if luna else str(an)
    if gasite:
        messages.info(request, ngettext(
            "%(numar)s message for %(departament)s in %(perioada)s.",
            "%(numar)s messages for %(departament)s in %(perioada)s.",
            len(gasite),
        ) % {"numar": len(gasite), "departament": dep.nume_local, "perioada": perioada})
    else:
        messages.info(request, _("No messages for %(departament)s in %(perioada)s.") % {
            "departament": dep.nume_local, "perioada": perioada,
        })
    tipuri = {t.code: t for t in MessageType.objects.all()}
    for m in gasite:
        m["tip"] = tipuri.get(m["date"].get("tip_mesaj"))
        # every field of the file, whatever they are: the page doesn't need to know their names
        m["campuri"] = [(cheie, _text_camp(valoare)) for cheie, valoare in m["date"].items() if cheie != "mesaj"]
    return render(request, "instruments/mesaje.html", {"departament": dep, "perioada": perioada, "mesaje": gasite})


# ---------- Adding an instrument (lab 5) ----------


def adauga_instrument(request):
    """/produse/adauga: a ModelForm for a new instrument, whose price is worked out from two inputs.

    Lab 8: only for accounts with the permission to add instruments (the group
    Administratori_produse has it); anyone else gets the 403 page with its own title and text."""
    if not request.user.has_perm("instruments.add_instrument"):
        # in Romanian, the lab's words: "Eroare adaugare produse", "Nu ai voie să adaugi instrumente muzicale."
        return raspuns_403(request, _("Error adding products"), _("You aren't allowed to add musical instruments."))
    if request.method == "POST":
        form = InstrumentForm(request.POST)
        if form.is_valid():
            # commit=False: the instrument is built from the form but not saved yet,
            # so the price (not one of the form's columns) can be set first
            instrument = form.save(commit=False)
            instrument.price = form.pret_vanzare()
            instrument.save()
            form.save_m2m()  # many-to-many fields need the saved instrument's id
            messages.success(request, _("%(nume)s is in the shop, at %(pret)s.") % {"nume": instrument.name, "pret": monede.pret(instrument.price)})
            return redirect(instrument)  # an object with get_absolute_url() redirects to its page
        messages.error(request, _("The instrument wasn't added. The notes next to the fields say what to change."))
    else:
        form = InstrumentForm()
    return render(request, "instruments/instrument_form.html", {"form": form})


@doar_administratori_site
def accesare(request, id):
    """/accesare<id>: one visit in detail. `id` arrives as text, because it comes from the URL."""
    id_cerut = int(id)
    gasita = jurnal.gaseste(id_cerut)
    return render(
        request,
        "instruments/accesare.html",
        {"a": gasita, "id_cerut": id_cerut, "zile_arhivare": settings.ACCESARI_ARHIVATE_DUPA_ZILE},
        status=200 if gasita else 404,  # "not found" for an id that doesn't exist
    )


def _valori(request, nume):
    """Every value of a parameter, whether repeated or comma separated:
    ?iduri=1,3&iduri=5 → ["1", "3", "5"]."""
    return [bucata.strip() for valoare in request.GET.getlist(nume) for bucata in valoare.split(",") if bucata.strip()]


@doar_administratori_site
def log(request):
    """/log: the visits in the table (since lab 9 they survive a restart, until the monthly
    archiving moves the old ones into a zip). The parameters choose what's shown:

    iduri=1,3 (or iduri=1&iduri=3)  only these visits, in this order
    dubluri=true                    with iduri: a repeated id is shown every time (default false: once)
    ultimele=n                      only the last n visits (of those chosen by iduri, if given)
    tabel=tot or tabel=id,pagina    a table with all columns, or with these columns
    accesari=nr                     how many visits since the server started, and how many in the table
    accesari=detalii                the date and time of every visit
    """
    mesaje = []  # (kind, text) shown at the top: kind "eroare" (bad parameter) or "atentie"
    toate = jurnal.toate()
    selectie = None  # the visits shown; None: all of them, read only if a list is needed

    # --- iduri and dubluri
    if "iduri" in request.GET:
        dubluri_text = request.GET.get("dubluri", "false").lower()
        if dubluri_text not in ("true", "false"):
            mesaje.append(("eroare", _("dubluri can be true or false, not “%(text)s”; false was used.") % {"text": dubluri_text}))
        dubluri = dubluri_text == "true"

        valori = _valori(request, "iduri")
        gresite = [v for v in valori if not v.isdecimal()]
        if gresite:
            mesaje.append(("eroare", _("The ids are whole numbers; these were left out: %(lista)s.") % {"lista": ", ".join(gresite)}))
        iduri = [int(v) for v in valori if v.isdecimal()]
        if not dubluri:
            iduri = list(dict.fromkeys(iduri))  # keeps the first of each id, in order

        dupa_id = {a.id: a for a in toate.filter(pk__in=iduri)}
        lipsa = [i for i in dict.fromkeys(iduri) if i not in dupa_id]
        if lipsa:
            mesaje.append(("atentie", _("There are no visits with the id: %(lista)s.") % {"lista": ", ".join(map(str, lipsa))}))
        selectie = [dupa_id[i] for i in iduri if i in dupa_id]

    # --- ultimele
    mesaj_final = None  # shown at the end of the list, as the lab asks
    if selectie is None:
        selectie = list(toate)
    if "ultimele" in request.GET:
        text = request.GET.get("ultimele", "")
        if text.isdecimal():
            n = int(text)
            if n > len(selectie):
                # In Romanian, the lab's exact wording, with k and n filled in.
                mesaj_final = _("There are only %(k)s visits, not the %(n)s asked for") % {"k": len(selectie), "n": n}
            selectie = selectie[-n:] if n else []  # careful: selectie[-0:] would be the whole list
        else:
            mesaje.append(("eroare", _("ultimele has to be a whole number, not “%(text)s”.") % {"text": text}))

    # --- accesari=nr / accesari=detalii (about all the visits, not only the ones shown)
    total = de_la_pornire = date = None
    ce = request.GET.get("accesari")
    if ce == "nr":
        # lab 2 asks for the visits since the server started; since lab 9 the table keeps the older ones too
        de_la_pornire = cate_accesari(jurnal.de_la_pornire())
        total = cate_accesari(toate.count())
    elif ce == "detalii":
        date = [(a.id, a.data_text()) for a in toate]
    elif ce is not None:
        mesaje.append(("eroare", _("accesari can be nr or detalii, not “%(text)s”.") % {"text": ce}))

    # --- tabel
    tabel = None
    if "tabel" in request.GET:
        coloane = _valori(request, "tabel")
        if "tot" in coloane:
            coloane = list(COLOANE)
        necunoscute = [c for c in coloane if c not in COLOANE]
        if necunoscute or not coloane:
            mesaje.append((
                "eroare",
                (_("Unknown columns: %(lista)s.") % {"lista": ", ".join(necunoscute)} + " " if necunoscute else "")
                + _("The possible columns are: tot, %(lista)s.") % {"lista": ", ".join(COLOANE)},
            ))
        coloane = [c for c in dict.fromkeys(coloane) if c in COLOANE]
        if coloane:
            tabel = {
                "antet": [COLOANE[c][0] for c in coloane],
                # each row with its visit, for the SQL column (sql=true)
                "randuri": [([COLOANE[c][1](a) for c in coloane], a) for a in selectie],
            }

    # --- sql (lab 11, task 3): each visit's SQL commands, their time, and how many in all
    cu_sql = False
    if "sql" in request.GET:
        text = request.GET.get("sql", "").lower()
        if text in ("true", "false"):
            cu_sql = text == "true"
        else:
            mesaje.append(("eroare", _("sql can be true or false, not “%(text)s”.") % {"text": request.GET.get("sql")}))
    total_sql = aceasta_afisata = None
    if cu_sql:
        # the lists are read only now, for the visits shown (toate() leaves the column out)
        comenzi = dict(Accesare.objects.filter(pk__in={a.pk for a in selectie}).values_list("pk", "sql"))
        total_sql = 0
        for a in selectie:
            if a.pk == request.accesare.pk:
                # this page's own visit: its list is written when the page is ready, so the template
                # takes it from the debug context processor's sql_queries, as it is while drawing
                a.aceasta = True
                aceasta_afisata = True
            else:
                a.comenzi_sql = comenzi.get(a.pk) or []
                total_sql += len(a.comenzi_sql)

    (pagini_min, vizite_min), (pagini_max, vizite_max) = jurnal.pagini_extreme()
    return render(request, "instruments/log.html", {
        "parametri": request.accesare.parametri_text(),
        # repeated names (?iduri=1&iduri=2) count once: it's one parameter with several values
        "numar_parametri": cati_parametri(len(request.GET)),
        "zile_arhivare": settings.ACCESARI_ARHIVATE_DUPA_ZILE,
        "mesaje": mesaje,
        "mesaj_final": mesaj_final,
        "selectie": selectie,
        "tabel": tabel,
        "total": total,
        "de_la_pornire": de_la_pornire,
        "date": date,
        "pagini_min": pagini_min,
        "vizite_min": cate_accesari(vizite_min),
        "pagini_max": pagini_max,
        "vizite_max": cate_accesari(vizite_max),
        "cu_sql": cu_sql,
        "total_sql": total_sql,  # the other visits'; the template adds this page's own
        "aceasta_afisata": aceasta_afisata,
        # this page's SQL so far, collected by AccesariMiddleware: used when sql_queries isn't
        # there (the debug context processor gives it only with DEBUG on, to INTERNAL_IPS)
        "sql_aceasta": getattr(request, "sql_colectat", []),
    })
