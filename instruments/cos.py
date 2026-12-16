"""The cart, and turning it into an order.

The cart lives in the visitor's session, so it works without an account. The session keeps
only {"<instrument id>": quantity}. Names, prices and stock are read from the database each
time the cart is shown, so a price change shows up at once. The keys are text because the
session is saved as JSON, and JSON keys can only be text.

Logging in keeps the cart: Django's login() gives the session a new id but keeps what's in
it. Logging out empties it, along with the rest of the session.
"""
from dataclasses import dataclass

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import get_language, gettext

from .models import Instrument, Order, OrderItem

CHEIE = "cos"


@dataclass
class Rand:
    """One line of the cart: an instrument and how many."""

    instrument: Instrument
    cantitate: int

    @property
    def subtotal(self):
        return self.instrument.price * self.cantitate


class Cos:
    def __init__(self, request):
        self.sesiune = request.session
        self.continut = {cheie: int(numar) for cheie, numar in self.sesiune.get(CHEIE, {}).items()}

    def __len__(self):
        """How many instruments in all: 2 guitars and 1 bass are 3. len(cos) calls this."""
        return sum(self.continut.values())

    def cantitate(self, instrument):
        return self.continut.get(str(instrument.pk), 0)

    def adauga(self, instrument, cantitate=1):
        """Adds, without going past the stock. Returns how many are in the cart now."""
        return self.seteaza(instrument, self.cantitate(instrument) + cantitate)

    def seteaza(self, instrument, cantitate):
        """Sets the quantity, between 0 (out of the cart) and the stock. Returns it."""
        cantitate = max(0, min(cantitate, instrument.stock))
        if cantitate:
            self.continut[str(instrument.pk)] = cantitate
        else:
            self.continut.pop(str(instrument.pk), None)
        self._salveaza()
        return cantitate

    def scoate(self, id):
        self.continut.pop(str(id), None)
        self._salveaza()

    def goleste(self):
        self.continut = {}
        self._salveaza()

    def randuri(self, rezervate=None):
        """The cart's lines, with their instruments (one query for all of them).

        Since the visitor added them, an instrument may have been sold out or taken off the site.
        Those lines are lowered to the stock or dropped, and returned as the second value, so the
        page can say what changed. rezervate: {"<instrument id>": quantity} this cart holds already
        (a card payment still open), which count as in stock for it.
        """
        rezervate = rezervate or {}
        instrumente = Instrument.objects.filter(pk__in=self.continut).select_related("category")
        dupa_id = {str(i.pk): i for i in instrumente}
        randuri, schimbate = [], []
        for cheie, cantitate in list(self.continut.items()):
            instrument = dupa_id.get(cheie)
            stoc = instrument.stock + rezervate.get(cheie, 0) if instrument else 0
            if instrument is None or stoc == 0:
                del self.continut[cheie]
                schimbate.append(instrument)
            elif cantitate > stoc:
                self.continut[cheie] = stoc
                schimbate.append(instrument)
                randuri.append(Rand(instrument, stoc))
            else:
                randuri.append(Rand(instrument, cantitate))
        if schimbate:
            self._salveaza()
        return randuri, schimbate

    def _salveaza(self):
        # assigning to the session marks it as changed, so Django saves it at the end of the request
        if self.continut:
            self.sesiune[CHEIE] = self.continut
        else:
            self.sesiune.pop(CHEIE, None)


def total(randuri):
    return sum((r.subtotal for r in randuri), 0)


# ---------- Placing the order ----------


class StocInsuficient(Exception):
    """Between the cart page and "Place the order", someone else bought some of these."""


def text_adresa(nume, strada, oras, judet, telefon):
    """The address as the courier needs it, copied into the order: if the customer's saved address
    changes later, the order still says where it went."""
    return "\n".join(x for x in (nume, strada, f"{oras}, {judet}", gettext("Romania"), telefon) if x)


def plaseaza_comanda(cos, *, email, nume, telefon, curier, plata, utilizator=None, strada="", oras="", judet=""):
    """Turns the cart into an order and takes the instruments out of the stock. utilizator is None
    for a guest.

    All of it happens in one transaction: either the order, its lines and the new stock are all
    saved, or nothing is. select_for_update() locks the instruments' rows until the end. If two
    people order the last guitar at the same moment, the second one waits for the first to
    finish, then sees a stock of 0 and gets StocInsuficient instead of an order.

    A card order is only a hold until it's paid (status "placed"); a cash-on-delivery order is
    confirmed at once (the caller then starts it: comenzi.confirma()).
    """
    cu_cardul = plata == Order.Payment.CARD
    with transaction.atomic():
        instrumente = {str(i.pk): i for i in Instrument.objects.select_for_update().filter(pk__in=cos.continut)}
        lipsa = [
            instrumente.get(cheie)
            for cheie, cantitate in cos.continut.items()
            if cheie not in instrumente or instrumente[cheie].stock < cantitate
        ]
        if lipsa or not cos.continut:
            raise StocInsuficient(lipsa)

        comanda = Order.objects.create(
            user=utilizator,
            email=email,
            limba=get_language(),  # its emails and its invoice are in the language it was placed in
            full_name=nume,
            phone=telefon,
            by_courier=curier,
            payment_method=plata,
            status=Order.Status.PLACED if cu_cardul else Order.Status.PROCESSING,
            confirmed_at=None if cu_cardul else timezone.now(),
            delivery_address=text_adresa(nume, strada, oras, judet, telefon) if curier else "",
            delivery_city=oras if curier else "",
            delivery_county=judet if curier else "",
        )
        OrderItem.objects.bulk_create(
            OrderItem(order=comanda, instrument=instrumente[cheie], quantity=cantitate, unit_price=instrumente[cheie].price)
            for cheie, cantitate in cos.continut.items()
        )
        for cheie, cantitate in cos.continut.items():
            # F("stock"): "the stock column, as it is in the database", so the subtraction
            # happens in SQL (UPDATE ... SET stock = stock - 2), not on a number read earlier
            Instrument.objects.filter(pk=cheie).update(stock=F("stock") - cantitate)
    # The cart is emptied by the view, once the order is really under way: for a card payment,
    # only once it's paid (views_cos.termina_plata), so going back to change something finds the
    # cart as it was.
    return comanda
