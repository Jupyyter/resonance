"""The site's visit log: what a visit can do (lab 1), and what the /log page needs (lab 2).

The visits themselves are the Accesare model (models.py), in the database since lab 9: they
survive a restart. They're recorded by AccesariMiddleware (middleware.py), once per request to
one of the shop's pages, so the views don't have to remember to do it. Once they're older than
settings.ACCESARI_ARHIVATE_DUPA_ZILE, the monthly task moves them into a zip (programare.py).
"""
from collections import Counter
from urllib.parse import urlsplit

from django.urls import URLPattern, reverse
from django.utils import timezone, translation
from django.utils.html import format_html
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from .dates import FORMAT_DATA, FORMAT_ORA, formateaza_data


class MetodeAccesare:
    """What a visit knows how to do: the Accesare model (models.py) inherits all of this.

    Lab 1 had Accesare as a plain class, its visits in a list in memory, lost at every restart.
    Since lab 9 it's a model: every visit is a row of the instruments_accesare table, kept until
    the monthly archiving (programare.arhiveaza_accesari) moves the old ones into a zip file.
    """

    @classmethod
    def din_cerere(cls, request):
        """Records a visit from a Django request: creates it, saves it and prints it."""
        utilizator = getattr(request, "user", None)
        accesare = cls.objects.create(
            ip_client=getattr(request, "ip_client", None),  # set by IpMiddleware
            url=request.build_absolute_uri(),
            parametri=dict(request.GET.lists()),  # {"a": ["1", "2"]}: a name can appear several times
            utilizator=utilizator if utilizator is not None and utilizator.is_authenticated else None,
        )
        # shows in the terminal where "runserver" is running; in Romanian, as lab 1 asks, whatever
        # language the page is in
        with translation.override("ro"):
            print(accesare, end="\n\n")
        return accesare

    def lista_parametri(self):
        """[(name, value), ...]: the value is None if the parameter was given without a value
        (?a or ?a=), a list if it appeared several times, otherwise the single value."""
        lista = []
        for nume, valoare in self.parametri.items():
            valori = [v for v in (valoare if isinstance(valoare, list) else [valoare]) if v not in ("", None)]
            if not valori:
                lista.append((nume, None))
            elif len(valori) == 1:
                lista.append((nume, valori[0]))
            else:
                lista.append((nume, valori))
        return lista

    def parametri_text(self):
        """lista_parametri() as readable text, for the pages: [("data", "zi"), ("a", "1, 2")]."""
        return [
            (nume, _("(no value)") if valoare is None else ", ".join(valoare) if isinstance(valoare, list) else valoare)
            for nume, valoare in self.lista_parametri()
        ]

    def string_url(self):
        """The whole address, with the query string: http://127.0.0.1:8000/info?data=zi"""
        return self.url

    def pagina(self):
        """Only the page inside the app, without domain or parameters: "/" or "/info"."""
        return pagina_din_cale(urlsplit(self.url).path)

    def data_text(self):
        """Date and time of the visit, as text: "Joi, 19 Noiembrie 2026, 14:03:51" (in English on the
        pages in English)."""
        return formateaza_data(timezone.localtime(self.data), f"{FORMAT_DATA}, {FORMAT_ORA}")

    def calculeaza_data(self, ce="", format=FORMAT_DATA):
        """The HTML of the "Data și ora" section, for the moment of this visit.

        ce = "zi"   → only the date (day, month, year), written with `format`
        ce = "timp" → only the time (hours, minutes, seconds)
        anything else, or nothing → both

        format_html escapes the text it inserts and marks the result as safe HTML, so a template
        can show it as it is (a plain string with tags in it would be escaped by the template).
        """
        moment = timezone.localtime(self.data)  # saved in UTC, shown in the shop's time zone
        zi = formateaza_data(moment, format)
        ora = formateaza_data(moment, FORMAT_ORA)
        if ce == "zi":
            text = zi
        elif ce == "timp":
            text = ora
        else:
            text = _("%(zi)s, at %(ora)s") % {"zi": zi, "ora": ora}
        return format_html("<section><h2>{}</h2><p>{}</p></section>", _("Date and time"), text)

    def __str__(self):
        campuri = {
            "id": self.id,
            "ip_client": self.ip_client,
            "string_url": self.string_url(),
            "pagina": self.pagina(),
            "data": self.data_text(),
            "lista_parametri": self.lista_parametri(),
        }
        return "\n".join(f"{camp}: {valoare}" for camp, valoare in campuri.items())


# When this server started: the module is loaded once, at the start. /log?accesari=nr counts the
# visits since then (lab 2), next to all those in the table (lab 9 keeps them across restarts).
PORNIT_LA = timezone.now()


def de_la_pornire():
    """How many visits there have been since the server started."""
    return toate().filter(data__gte=PORNIT_LA).count()


def toate():
    """Every visit still in the table, oldest first (the archived ones are in the zip files)."""
    from .models import Accesare  # here: models.py imports this module

    # lab 11: without each visit's SQL commands (a long list), read only where they're shown
    return Accesare.objects.order_by("id").defer("sql")


def pagina_din_cale(cale):
    """"/info" from "/info", also when the app is mounted lower, e.g. "/shop/info" → "/info"."""
    radacina = reverse("instruments:index")  # where the app starts: "/" now
    if cale.startswith(radacina):
        cale = "/" + cale[len(radacina):]
    return cale


def gaseste(id_accesare):
    """The visit with this id, or None."""
    return toate().filter(pk=id_accesare).first()


def pagini_fara_parametri():
    """Every page of the app that has a fixed address ("/", "/info", ...), visited or not.

    It reads the app's own urlpatterns, so a page added there is counted here too.
    /accesare<id> is left out: it's a family of pages, not one page.
    """
    from . import urls  # imported here: urls.py imports the views, which import this module

    pagini = []
    for model in urls.urlpatterns:
        if isinstance(model, URLPattern) and model.name and model.pattern.regex.groups == 0:
            pagini.append(pagina_din_cale(reverse(f"{urls.app_name}:{model.name}")))
    return pagini


def pagini_extreme():
    """The least and the most visited pages: ((pages, visits), (pages, visits)).

    Pages nobody has visited count with 0 visits. Several pages can share first or last place,
    so each side is a list.
    """
    vizite = Counter({pagina: 0 for pagina in pagini_fara_parametri()})
    # only the url column is read: a page is worked out from it, like Accesare.pagina() does
    vizite.update(pagina_din_cale(urlsplit(url).path) for url in toate().values_list("url", flat=True))
    if not vizite:
        return ([], 0), ([], 0)
    minim, maxim = min(vizite.values()), max(vizite.values())
    return (
        (sorted(p for p, n in vizite.items() if n == minim), minim),
        (sorted(p for p, n in vizite.items() if n == maxim), maxim),
    )


def cate_accesari(numar):
    """ "5 visits"; in Romanian, with its three plural forms: 1 accesare, 5 accesări, 20 de accesări
    (the .po file's Plural-Forms line says which number takes which)."""
    return ngettext("%(numar)s visit", "%(numar)s visits", numar) % {"numar": numar}


def cati_parametri(numar):
    """1 parametru, 2 parametri, 20 de parametri."""
    return ngettext("%(numar)s parameter", "%(numar)s parameters", numar) % {"numar": numar}


# The columns /log?tabel=... can show: name in the address → (column title, how to get the value).
COLOANE = {
    "id": ("Id", lambda a: a.id),
    "ip_client": (gettext_lazy("Client's IP"), lambda a: a.ip_client or _("unknown")),
    "url": ("URL", lambda a: a.string_url()),
    "pagina": (gettext_lazy("Page"), lambda a: a.pagina()),
    "data": (gettext_lazy("When"), lambda a: a.data_text()),
    "parametri": (gettext_lazy("Parameters"), lambda a: "; ".join(f"{n} = {v}" for n, v in a.parametri_text()) or "—"),
}
