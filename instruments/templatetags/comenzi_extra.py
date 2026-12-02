"""{% load comenzi_extra %}: how the order pages write moments: "today, 14:32", or
"Friday 27 November, 09:15". The same words as the emails (emailuri.cand)."""
from django import template

from ..emailuri import cand as _cand
from ..emailuri import iban_ascuns as _iban_ascuns

register = template.Library()


@register.filter
def cand(moment):
    return _cand(moment) if moment else ""


@register.filter
def iban_ascuns(iban):
    return _iban_ascuns(iban)
