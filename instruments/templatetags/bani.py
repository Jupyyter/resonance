"""Amounts of money in the templates: {% load bani %}. The rules are in monede.py."""
from django import template

from .. import monede

register = template.Library()


@register.filter
def pret(lei):
    """A price from the database (in lei), in the page's currency:
    {{ instrument.price|pret }} → €903.54 in English, 4.599 lei in Romanian."""
    return monede.pret(lei)


@register.filter
def suma(valoare, moneda=None):
    """An amount already worked out, with its currency: an order's, in the one it was placed in
    ({{ comanda.total|suma:comanda.moneda }}), or the cart's, in the page's ({{ r.subtotal|suma }})."""
    return monede.scrie(valoare, moneda or monede.moneda_paginii())
