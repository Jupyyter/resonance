"""{% load comenzi_extra %}: how the order pages write moments. One that has passed: "today, 14:32",
or "Friday 27 November, 09:15", the same words as the emails (emailuri.cand). One still to come, when
it depends on the courier: "today", "tomorrow", or "Friday 18 December"."""
from django import template
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _

from ..emailuri import cand as _cand
from ..emailuri import iban_ascuns as _iban_ascuns
from ..emailuri import ziua

register = template.Library()


@register.filter
def cand(moment):
    return _cand(moment) if moment else ""


@register.filter
def estimat(moment):
    peste = (timezone.localtime(moment).date() - timezone.localdate()).days
    if settings.DELIVERY_SPEED > 1 or peste > 1:
        return ziua(moment)
    return _("tomorrow") if peste == 1 else _("today")  # also what's late: a refund Stripe hasn't answered yet


@register.filter
def iban_ascuns(iban):
    return _iban_ascuns(iban)
