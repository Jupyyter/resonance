"""The checkout page, as long with many saved addresses and cards as with one, and the orders' numbers.
Run with the others:  python manage.py test instruments
"""
import json
import re
from unittest.mock import patch

from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Address, Brand, Category, Distributor, Instrument, Order, OrderItem, User

CARDURI = [{"id": f"pm_{n}", "eticheta": f"Visa •••• {4240 + n}", "expira": "12/29"} for n in range(1, 8)]
STRAZI = ["Strada Lunii", "Strada Florilor", "Calea Victoriei", "Strada Marii", "Strada Fabricii", "Strada Teilor", "Strada Nucilor"]


class CuInstrument(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.chitara = Instrument.objects.create(
            name="Stratocaster", description="Plays.", price=4599, stock=9,
            category=Category.objects.create(name="Guitars", description="Strings.", icon="guitar"),
            brand=Brand.objects.create(name="Fender", country="USA"),
            distributor=Distributor.objects.create(name="Test SRL", email="t@example.com"),
        )
        cls.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Pop", phone="0721 000 000")


@override_settings(STRIPE_SECRET_KEY="sk_test_x", STRIPE_WEBHOOK_SECRET="")
class LungimeaPaginiiTest(CuInstrument):
    def setUp(self):
        self.client.force_login(self.ana)
        self.client.post("/cos/cumpara", json.dumps({"produse": {str(self.chitara.pk): {"cantitate": 1}}}), content_type="application/json")
        self.carduri = []
        for nume, inlocuitor in (("carduri", lambda utilizator: self.carduri), ("configurat", lambda: True)):
            fals = patch(f"instruments.plati.{nume}", inlocuitor)
            fals.start()
            self.addCleanup(fals.stop)

    def salvate(self, adrese, carduri):
        """This many saved addresses and cards; the first address is the default."""
        self.ana.addresses.all().delete()
        for n in range(adrese):
            Address.objects.create(user=self.ana, label=f"Place {n + 1}", full_name="Ana Pop", phone="0721 000 000",
                                   street=f"{STRAZI[n]} {n + 1}", city="Iași", county="Iași", is_default=n == 0)
        self.carduri = CARDURI[:carduri]
        return list(self.ana.addresses.order_by("label"))

    def pagina(self, date=None):
        raspuns = self.client.post("/cos/comanda", date) if date else self.client.get("/cos/comanda")
        self.assertEqual(raspuns.status_code, 200)
        return raspuns.content.decode()

    @staticmethod
    def pe_pagina(html):
        """The choices on the page itself: without the windows, which are closed until asked for."""
        return re.findall(r'<label class="alegere">.*?<strong[^>]*>(.*?)</strong>', re.sub(r"(?s)<dialog.*?</dialog>", "", html), re.S)

    @staticmethod
    def in_fereastra(html, id):
        """The names in one of the windows, and the one marked as chosen."""
        fereastra = re.search(rf'(?s)<dialog id="{id}".*?</dialog>', html)[0]
        return (re.findall(r"<strong data-titlu>(.*?)</strong>", fereastra),
                re.findall(r'data-valoare="([^"]+)" aria-pressed="true"', fereastra))

    def test_la_fel_de_lunga_cu_multe(self):
        self.salvate(1, 1)
        una = self.pe_pagina(self.pagina())
        self.assertEqual(una, ["By courier, to an address", "Collect it from the shop", "Place 1", "A new address",
                               "Visa •••• 4241", "A new card", "In cash, to the courier"])
        adrese = self.salvate(7, 7)
        html = self.pagina()
        self.assertEqual(self.pe_pagina(html), una)
        # all of them are in the windows, the chosen one marked
        self.assertEqual(self.in_fereastra(html, "alege-adresa"), ([a.label for a in adrese], [str(adrese[0].pk)]))
        self.assertEqual(self.in_fereastra(html, "alege-card"), ([c["eticheta"] for c in CARDURI], ["card:pm_1"]))
        self.assertIn('commandfor="alege-adresa" command="show-modal"', html)
        self.assertIn("js/comanda.js", html)

    def test_una_singura_nu_are_ce_schimba(self):
        self.salvate(1, 1)
        html = self.pagina()
        self.assertNotIn("alege-adresa", html)
        self.assertNotIn("alege-card", html)
        self.assertNotIn("js/comanda.js", html)
        self.assertIn("Manage your addresses", html)

    def test_cea_aleasa_ramane_pe_pagina(self):
        """Picked in the windows (comanda.js puts them in the page's fields), then "Review the order":
        the page comes back with the same two."""
        adrese = self.salvate(5, 4)
        html = self.pagina({"livrare": "curier", "adresa": adrese[3].pk, "plata": "card:pm_3"})
        self.assertIn('id="revizuire"', html)
        self.assertIn(f'<input type="radio" name="adresa" value="{adrese[3].pk}" id="id_adresa_salvata" checked>', html)
        self.assertIn('<input type="radio" name="plata" value="card:pm_3" id="id_plata_salvat" checked>', html)
        self.assertEqual(self.pe_pagina(html)[2:5], ["Place 4", "A new address", "Visa •••• 4243"])
        self.assertEqual(self.in_fereastra(html, "alege-adresa")[1], [str(adrese[3].pk)])
        self.assertIn(f"{STRAZI[3]} 4, Iași", html)

    def test_comanda_merge_la_adresa_aleasa(self):
        adrese = self.salvate(4, 0)
        self.client.post("/cos/comanda", {"livrare": "curier", "adresa": adrese[2].pk, "plata": "cash_on_delivery", "confirmat": "da"})
        self.assertIn(f"{STRAZI[2]} 3", Order.objects.get().delivery_address)

    def test_o_adresa_noua_lasa_la_vedere_una_salvata(self):
        self.salvate(3, 0)
        html = self.pagina({"livrare": "curier", "adresa": "noua", "plata": "cash_on_delivery"})
        self.assertIn('value="noua" id="id_adresa_noua" checked', html)
        self.assertEqual(self.pe_pagina(html)[2:4], ["Place 1", "A new address"])
        self.assertEqual(html.count("Fill this in."), 3)  # its street, city and county; the name and phone are the account's

    def test_fara_adrese_salvate(self):
        """Nothing to choose from: no tiles, only the fields."""
        self.salvate(0, 0)
        html = self.pagina()
        self.assertIn('<input type="hidden" name="adresa" value="noua">', html)
        self.assertNotIn("A new address", self.pe_pagina(html))
        self.assertIn("By card", self.pe_pagina(html))

    def test_adresa_altcuiva(self):
        self.salvate(1, 0)
        ion = User.objects.create_user("ion", "ion@example.com", "parola-lunga-123")
        a_lui = Address.objects.create(user=ion, label="Home", full_name="Ion", phone="0721 000 001", street="Strada 1", city="Iași", county="Iași")
        html = self.pagina({"livrare": "curier", "adresa": a_lui.pk, "plata": "cash_on_delivery", "confirmat": "da"})
        self.assertIn("is not one of the available choices", html)
        self.assertFalse(Order.objects.exists())


class NumarulComenziiTest(CuInstrument):
    """An order is called by its number, RES-4831-7059, not by its place in the database (1, 2, 3...)."""

    def comanda(self, **altele):
        comanda = Order.objects.create(**{"email": "maria@example.com", "full_name": "Maria Ionescu", "by_courier": False,
                                          "payment_method": "card", "status": "processing", "confirmed_at": timezone.now(), **altele})
        OrderItem.objects.create(order=comanda, instrument=self.chitara, quantity=1, unit_price=self.chitara.price)
        return comanda

    def test_forma(self):
        numere = [self.comanda().numar for _ in range(6)]
        for numar in numere:
            self.assertRegex(numar, r"^RES-\d{4}-\d{4}$")
        self.assertEqual(len(set(numere)), 6)
        # nobody can tell how many there were before, or what the next one is
        valori = [int(re.sub(r"\D", "", numar)) for numar in numere]
        self.assertNotEqual([b - a for a, b in zip(valori, valori[1:])], [1] * 5)

    def test_ramane_acelasi(self):
        comanda = self.comanda()
        numar = comanda.numar
        comanda.status = Order.Status.DELIVERED
        comanda.save()
        comanda.refresh_from_db()
        self.assertEqual(comanda.numar, numar)

    def test_unul_ocupat_nu_se_da_a_doua_oara(self):
        prima = self.comanda()
        with patch("instruments.models.numar_de_comanda", side_effect=[prima.numar, prima.numar, "RES-0000-0001"]):
            self.assertEqual(self.comanda().numar, "RES-0000-0001")
        with self.assertRaises(IntegrityError), transaction.atomic():  # the database wouldn't allow it either
            Order.objects.filter(pk=prima.pk).update(numar="RES-0000-0001")

    def test_peste_tot_acelasi_numar(self):
        comanda = self.comanda(user=self.ana, email="ana@example.com", paid_at=timezone.now())
        self.client.force_login(self.ana)
        self.assertEqual(comanda.get_absolute_url(), f"/profil/comenzi/{comanda.numar}")
        for adresa in ("/profil/comenzi", f"/profil/comenzi/{comanda.numar}", f"/comanda/{comanda.cod}/chitanta", f"/comanda/{comanda.cod}/anuleaza"):
            with self.subTest(adresa=adresa):
                pagina = self.client.get(adresa, follow=True)
                self.assertContains(pagina, comanda.numar)
                self.assertNotRegex(pagina.content.decode(), rf"(?i)order\s+(no\.?\s*)?#?{comanda.pk}\b")
        self.assertEqual(self.client.get(f"/profil/comenzi/{comanda.pk}").status_code, 404)

    def test_urmarire_oricum_e_scris(self):
        comanda = self.comanda()
        cifre = re.sub(r"\D", "", comanda.numar)
        for scris in (comanda.numar, comanda.numar.lower(), cifre, f"{cifre[:4]} {cifre[4:]}", f" #RES{cifre} "):
            with self.subTest(scris=scris):
                mail.outbox.clear()
                self.client.post("/urmarire", {"numar": scris, "email": "maria@example.com"})
                self.assertEqual(len(mail.outbox), 1)
                self.assertIn(f"/comanda/{comanda.cod}", mail.outbox[0].body)
        # a digit missing: said at once, instead of an email that never comes
        self.assertContains(self.client.post("/urmarire", {"numar": cifre[:7], "email": "maria@example.com"}), "this one has 7.")
