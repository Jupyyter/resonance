"""Money: in which currency a page shows it, and how it's written.

The shop's own currency is lei: the database has every price in lei (Instrument.price,
Service.price), and the admin shows and changes them so. What a visitor sees depends on the site's
language (settings.MONEDE): euro on the pages in English, lei on the ones in Romanian.

The price in euro is worked out from the one in lei, at the shop's fixed exchange rate
(settings.CURS_EUR, chosen in lab 11), rounded to the cent. That rounded price is the price: the
cart adds it up, the order saves it, Stripe charges it, so they always agree to the cent. The
cart, which is drawn in the browser, works it out the same way (static/js/cos.js, inMoneda).

An order keeps the currency it was placed in (Order.moneda; OrderItem.unit_price is in it). Its
page, its emails, its invoice and its refund say what was really paid, even on a page in the
other language, or after the exchange rate changes.

In the templates ({% load bani %}): {{ instrument.price|pret }} for a price from the database,
{{ comanda.total|suma:comanda.moneda }} for an amount that's already in some currency.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db.models import F
from django.db.models.functions import Round
from django.template.defaultfilters import floatformat
from django.utils.translation import get_language

LEI, EURO = "ron", "eur"  # the codes Stripe uses too
SIMBOLURI = {LEI: "lei", EURO: "€"}
CENT = Decimal("0.01")


def moneda_paginii():
    """The currency of the active language: the page's, or the reader's for an email."""
    return settings.MONEDE.get(get_language() or settings.LANGUAGE_CODE, LEI)


def simbol():
    """The page's currency as a label writes it: "Price, €", "Preț, lei"."""
    return SIMBOLURI[moneda_paginii()]


def in_moneda(lei, moneda=None):
    """A price from the database (in lei) in another currency, the page's unless it says which:
    4599 → 903.54 euro."""
    if (moneda or moneda_paginii()) == LEI:
        return lei
    return (Decimal(lei) / settings.CURS_EUR).quantize(CENT, rounding=ROUND_HALF_UP)


def in_lei(suma, moneda=None):
    """The other way round, for what's typed on a page in euro."""
    if (moneda or moneda_paginii()) == LEI:
        return suma
    return (Decimal(suma) * settings.CURS_EUR).quantize(CENT, rounding=ROUND_HALF_UP)


def scrie(suma, moneda):
    """An amount with its currency, the number in the page's language's format, its decimals only if
    it has any: "€903.54" and "12,990 lei" in English, "903,54 €" and "12.990 lei" in Romanian."""
    numar = floatformat(suma, "-2g")
    if moneda == EURO and get_language() != "ro":
        return f"€{numar}"
    return f"{numar} {SIMBOLURI[moneda]}"


def pret(lei):
    """A price from the database, as the page shows it: "€903.54", "4.599 lei"."""
    moneda = moneda_paginii()
    return scrie(in_moneda(lei, moneda), moneda)


def pret_in_sql():
    """The price column in the page's currency, as in_moneda() gives it, worked out by the
    database: so the price filters compare with the very prices the cards show."""
    if moneda_paginii() == LEI:
        return F("price")
    return Round(F("price") / settings.CURS_EUR, precision=2)
