"""Lab 11's template tags, loaded with {% load magazin %}.

Django has three kinds of custom tags, one of each here:
- a simple tag returns a value (here, HTML) from its arguments:
      {% produsul_zilei %}                                    task 5
- a block tag has an end tag, and works on what's between the two, rendered:
      {% pret_euro %}Price: {{ pret|pret_local }} RON{% endpret_euro %}     task 6
- an inclusion tag renders a template of its own with the context its function returns:
      {% vazute_azi %}                                        task 7

All three are on the site's lab version only (versiuni.py): the templates use them inside
{% if laborator %}.
"""
import re
from decimal import Decimal, InvalidOperation

from django import template
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import formats, timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .. import monede, versiuni
from ..cache_site import produsul_zilei as alege_produsul_zilei
from ..models import Instrument

register = template.Library()


# ---------- task 5: the instrument of the day ----------

@register.simple_tag(takes_context=True)
def produsul_zilei(context, varianta="lat"):
    """A banner with today's instrument of the day (cache_site.produsul_zilei: drawn once a day,
    kept in the cache until midnight). On that instrument's own page, nothing: it would advertise
    the page you're on. varianta: "lat" (wide, a page's width) or "ingust" (narrow, in a column)."""
    instrument = alege_produsul_zilei()
    pagina = context.get("instrument")
    if instrument is None or (isinstance(pagina, Instrument) and pagina.pk == instrument.pk):
        return ""
    return render_to_string("instruments/produsul_zilei.html", {"p": instrument, "varianta": varianta}, request=context.get("request"))


# ---------- task 6: the price, with the other currency on hover ----------

@register.filter
def pret_local(suma):
    """A price written the way the page's language writes numbers, always with two decimals:
    4.599,00 in Romanian (a comma before the decimals, as the lab asks), 4,599.00 in English."""
    return formats.number_format(suma, 2, use_l10n=True, force_grouping=True)


def _numar(text):
    """The number in the page's language's format (pret_local), as a Decimal, or None."""
    mii, zecimale = formats.get_format("THOUSAND_SEPARATOR"), formats.get_format("DECIMAL_SEPARATOR")
    curat = text.replace(" ", "").replace(" ", "").replace(mii, "").replace(zecimale, ".")
    try:
        return Decimal(curat)
    except InvalidOperation:
        return None


# "Preț: 4.599,00 RON": a label ending in ":", the number (digits, with the separators), RON
PRET_RON = re.compile(r"(?P<eticheta>[^\W\d_][\w\s]*:\s*)?(?P<numar>\d[\d.,\s ]*?)\s*RON\b")


def _doua_monede(text, lei, in_link=False):
    """A price as the page shows it (text), with the same one in the other currency in brackets after
    it, which shows only while the pointer is over the price: .doua-monede and .alta-moneda, in
    css/site.css. Euro on the pages in Romanian, lei on the ones in English."""
    if monede.moneda_paginii() == monede.EURO:
        cealalta = f"{pret_local(lei)} RON"
    else:
        cealalta = f"{pret_local(monede.in_moneda(lei, monede.EURO))} EUR"
    # tabindex: the keyboard can reach it, and so can a tap on a phone, which has no pointer to hover
    # with. Inside a link, the link itself has the focus (and HTML allows no tabindex in it).
    focus = "" if in_link else mark_safe(' tabindex="0"')
    return format_html('<span class="doua-monede"{}>{}<span class="alta-moneda"> ({})</span></span>', focus, text, cealalta)


class PretEuroNode(template.Node):
    def __init__(self, continut):
        self.continut = continut

    def render(self, context):
        text = self.continut.render(context)  # already escaped by the template, as usual

        def cu_cealalta(potrivire):
            lei = _numar(potrivire.group("numar"))
            if lei is None:
                return potrivire.group(0)
            aratat = potrivire.group(0)  # Preț: 4.599,00 RON
            if monede.moneda_paginii() == monede.EURO:
                aratat = f"{potrivire.group('eticheta') or ''}{monede.pret(lei)}"  # Price: €903.54
            return _doua_monede(mark_safe(aratat), lei)

        return mark_safe(PRET_RON.sub(cu_cealalta, text))


@register.tag("pret_euro")
def pret_euro(parser, token):
    """{% pret_euro %}Preț: 4.599,00 RON{% endpret_euro %} → Preț: 4.599,00 RON (903,54 EUR), the
    euro at settings.CURS_EUR lei. The part in euro shows only while the pointer is over the price
    (or it has the keyboard's focus): .doua-monede and .alta-moneda in css/site.css.

    The pages in English have every price in euro (monede.py), so there it's the other way round:
    Price: €903.54 (4,599.00 RON), the lei on hover."""
    if len(token.split_contents()) != 1:
        raise template.TemplateSyntaxError("{% pret_euro %} takes no arguments.")
    continut = parser.parse(("endpret_euro",))  # everything up to {% endpret_euro %}
    parser.delete_first_token()  # the end tag itself
    return PretEuroNode(continut)


@register.simple_tag(takes_context=True)
def pret_doua_monede(context, lei, in_link=False):
    """{% pret_doua_monede i.price %}: a price without a label, on the cards and in the short lists.
    What |pret gives; on the lab version, with the other currency on hover, like {% pret_euro %}'s.
    in_link=True inside a link."""
    request = context.get("request")
    if request is None or not versiuni.laborator(request):
        return monede.pret(lei)
    return _doua_monede(monede.pret(lei), lei, in_link)


# ---------- task 7: the instruments looked at today ----------

@register.inclusion_tag("instruments/vazute_azi.html", takes_context=True)
def vazute_azi(context, fara=None):
    """The last settings.VIZ_PROD instruments the logged-in account looked at today (their own
    pages), newest first, with their picture, name and price. Visitors who aren't logged in, and
    accounts that looked at nothing today, get nothing (an empty list: the template draws
    nothing). fara: an instrument to leave out, the one whose page this is."""
    request = context.get("request")
    utilizator = getattr(request, "user", None)
    if utilizator is None or not utilizator.is_authenticated:
        return {"instrumente": []}
    azi = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    instrumente = (
        Instrument.objects.filter(vizualizari__utilizator=utilizator, vizualizari__data__gte=azi)
        .select_related("category")
        .order_by("-vizualizari__data")
    )
    if fara is not None:
        instrumente = instrumente.exclude(pk=fara.pk)
    return {"instrumente": list(instrumente[: settings.VIZ_PROD]), "request": request}


# ---------- task 3: a SQL command's time, on /log ----------

@register.filter
def ms(comanda):
    """How long a SQL command took, in milliseconds: from AccesariMiddleware's lists
    ({"durata": ms}) or from the debug context processor's sql_queries ({"time": "0.001"}, seconds)."""
    if "durata" in comanda:
        return comanda["durata"]
    try:
        return float(comanda.get("time") or 0) * 1000
    except (TypeError, ValueError):
        return 0
