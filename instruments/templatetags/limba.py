"""{% load limba %}: the database's own words in the page's language (docs/limbi.md).

    {{ tag|cuvant:"tag" }}                      beginner → pentru începători
    {{ instrument.materials|cuvinte:"material" }}    alder, maple → arin, arțar
    {% imagine_indisponibila %}                 the address of the "Image unavailable" picture

Everything else on the pages uses Django's own tags, {% translate %} and {% blocktranslate %}.
"""
from django import template
from django.templatetags.static import static
from django.utils.translation import get_language

from ..vocabular import cuvant as _cuvant

register = template.Library()


@register.filter
def cuvant(text, fel):
    return _cuvant(text, fel)


@register.filter
def cuvinte(lista, fel):
    """A list of words, translated, joined with commas."""
    return ", ".join(_cuvant(text, fel) for text in lista or [])


@register.simple_tag
def imagine_indisponibila():
    """The picture of an instrument that has none (lab 4). It has "Image unavailable" drawn in it, so
    there's one for each language."""
    return static(f"imagini/imagine-indisponibila{'-ro' if get_language() == 'ro' else ''}.svg")
