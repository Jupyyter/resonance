"""The two currencies (monede.py): euro on the pages in English, lei on the ones in Romanian, and each
order in the one it was placed in. Run with the others:  python manage.py test instruments

How an amount reaches Stripe is in tests_plati.py; the price with its euro on hover, in tests_lab11.py.
"""
import json
import re
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone, translation

from . import facturi, livrare, monede, taskuri, versiuni
from .models import Brand, Category, Distributor, Instrument, Order, Service

OASPETE = {
    "email": "maria@example.com", "livrare": "curier", "plata": "cash_on_delivery", "nume": "Maria Ionescu",
    "telefon": "0721 000 111", "strada": "Strada Florilor 12", "oras": "Cluj-Napoca", "judet": "Cluj", "confirmat": "da",
}


@override_settings(CURS_EUR=Decimal("5.09"), MONEDE={"en": "eur", "ro": "ron"})
class CalculTest(SimpleTestCase):
    def test_moneda_limbii(self):
        for limba, moneda, simbol in (("en", "eur", "€"), ("ro", "ron", "lei")):
            with self.subTest(limba=limba), translation.override(limba):
                self.assertEqual((monede.moneda_paginii(), monede.simbol()), (moneda, simbol))
        with translation.override(None):  # a command that runs with no language: the site's default one
            self.assertEqual(monede.moneda_paginii(), "eur")

    def test_conversia(self):
        self.assertEqual(monede.in_moneda(Decimal("4599"), "eur"), Decimal("903.54"))
        self.assertEqual(monede.in_moneda(150, "eur"), Decimal("29.47"))
        self.assertEqual(monede.in_moneda(Decimal("4599"), "ron"), 4599)  # unchanged, not even rounded
        self.assertEqual(monede.in_lei(Decimal("100"), "eur"), 509)
        self.assertEqual(monede.in_lei(Decimal("100"), "ron"), 100)

    @override_settings(CURS_EUR=Decimal("5.12"))
    def test_jumatatea_de_cent_urca(self):
        """16 lei at 5.12 are 3.125 euro exactly: half a cent goes up, like on any bill, and like in cos.js."""
        self.assertEqual(monede.in_moneda(16, "eur"), Decimal("3.13"))

    def test_cum_se_scriu(self):
        cazuri = [
            ("en", Decimal("903.54"), "eur", "€903.54"), ("en", Decimal("1000"), "eur", "€1,000"), ("en", Decimal("12990.5"), "ron", "12,990.50 lei"),
            ("ro", Decimal("903.54"), "eur", "903,54 €"), ("ro", Decimal("12990"), "ron", "12.990 lei"), ("ro", 0, "ron", "0 lei"),
        ]
        for limba, suma, moneda, text in cazuri:
            with self.subTest(text=text), translation.override(limba):
                self.assertEqual(monede.scrie(suma, moneda), text)


class CuPreturi(TestCase):
    """Four instruments and a service, with their prices in lei, like the shop's."""

    @classmethod
    def setUpTestData(cls):
        cache.clear()
        categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.instrumente = [
            Instrument.objects.create(name=nume, description="Plays.", price=Decimal(pret), stock=5, category=categorie,
                                      brand=brand, distributor=distribuitor)
            for nume, pret in (("Ukulele", "333"), ("Squier", "1099"), ("Stratocaster", "4599"), ("Custom", "12990.90"))
        ]
        cls.strat = cls.instrumente[2]
        cls.strat.services.add(Service.objects.create(name="Basic setup", price=150))

    def pagina(self, adresa, limba="en", client=None, laborator=False, **altele):
        client = client or self.client
        client.cookies["django_language"] = limba
        client.cookies[versiuni.COOKIE] = versiuni.LABORATOR if laborator else ""
        with redirect_stdout(StringIO()):
            return client.get(adresa, **altele)

    def trimite(self, adresa, date_, limba="en"):
        self.client.cookies["django_language"] = limba
        with redirect_stdout(StringIO()):
            return self.client.post(adresa, date_)

    def comanda(self, limba, cate=2):
        """An order for Stratocasters, placed from the cart to the last button on the pages in this language."""
        self.client.cookies["django_language"] = limba
        with redirect_stdout(StringIO()):
            self.client.post("/cos/cumpara", json.dumps({"produse": {str(self.strat.pk): {"cantitate": cate}}}), content_type="application/json")
            self.client.post("/cos/comanda", OASPETE)
        return Order.objects.order_by("pk").last()


@override_settings(CURS_EUR=Decimal("5.09"), STRIPE_SECRET_KEY="")
class PreturilePeSiteTest(CuPreturi):
    @staticmethod
    def vizibil(raspuns):
        """The page's text, without its tags and scripts, and without what shows only on hover."""
        html = re.sub(r"<(script|style)\b.*?</\1>", " ", raspuns.content.decode(), flags=re.S)
        html = re.sub(r'<span class="alta-moneda">.*?</span>', " ", html)
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))

    def test_fiecare_pagina_intr_o_singura_moneda(self):
        """No lei on a page in English, no euro on one in Romanian, on either version of the site. The
        lab version's other currency is there only on hover (lab 11)."""
        for adresa in ("/", "/produse", f"/produse/{self.strat.pk}", "/categorii/Guitars", f"/branduri/{self.strat.brand_id}", "/services", "/cos_virtual"):
            for laborator in (False, True):
                with self.subTest(adresa=adresa, laborator=laborator):
                    en, ro = (self.vizibil(self.pagina(adresa, limba, laborator=laborator)) for limba in ("en", "ro"))
                    self.assertNotRegex(en, r"\blei\b|\bRON\b")
                    self.assertNotRegex(ro, r"€|\bEUR\b")
                    if laborator or adresa != "/":  # the normal home page has no price
                        self.assertRegex(en, r"€\d")
                        self.assertRegex(ro, r"\d lei\b|\d RON\b")

    def test_preturile(self):
        en, ro = self.pagina(f"/produse/{self.strat.pk}", "en"), self.pagina(f"/produse/{self.strat.pk}", "ro")
        self.assertContains(en, "Price: </span>€903.54")  # the word only for screen readers
        self.assertContains(en, "€29.47")  # the service
        self.assertContains(ro, "Preț: </span>4.599 lei")
        self.assertContains(ro, "150 lei")
        self.assertContains(self.pagina("/services", "en"), "from €15.72 a day")
        self.assertContains(self.pagina("/services", "ro"), "de la 80 lei pe zi")

    def test_cealalta_moneda_la_hover(self):
        """Lab 11, task 6, on the lab version only: the product's price as the lab writes it, and the
        short ones too, on the cards and in the lists of instruments."""
        adresa = f"/produse/{self.strat.pk}"
        self.assertContains(self.pagina(adresa, "ro", laborator=True), 'Preț: 4.599,00 RON<span class="alta-moneda"> (903,54 EUR)</span>')
        self.assertContains(self.pagina(adresa, "en", laborator=True), 'Price: €903.54<span class="alta-moneda"> (4,599.00 RON)</span>')
        self.assertContains(self.pagina("/produse", "ro", laborator=True), '4.599 lei<span class="alta-moneda"> (903,54 EUR)</span>')
        self.assertContains(self.pagina("/produse", "en", laborator=True), '€903.54<span class="alta-moneda"> (4,599.00 RON)</span>')
        # a price inside a link has no tabindex: HTML doesn't allow it there, and the link has the focus
        asemanatoare = self.pagina(adresa, "en", laborator=True).content.decode().split('class="asemanatoare"')[1].split("</ul>")[0]
        self.assertEqual((asemanatoare.count("alta-moneda"), asemanatoare.count("tabindex")), (3, 0))
        for limba in ("en", "ro"):
            for normala in ("/produse", adresa):
                self.assertNotContains(self.pagina(normala, limba), "alta-moneda")

    def test_cosul_din_browser_stie_moneda(self):
        """cos.js keeps the prices in lei, and gets what it needs to show them in the page's currency."""
        for limba, moneda in (("en", "eur"), ("ro", "ron")):
            pagina = self.pagina(f"/produse/{self.strat.pk}", limba)
            self.assertContains(pagina, f'<html lang="{limba}" data-moneda="{moneda}" data-curs="5.09">')  # 5.09 in Romanian too
            self.assertContains(pagina, 'data-pret="4599.00"')
        self.assertEqual(self.client.get(f"/cos/date?id={self.strat.pk}").json()["produse"][str(self.strat.pk)]["pret"], "4599.00")

    # ---------- the price filters ----------

    def nume(self, adresa, limba):
        return [i.name for i in self.pagina(adresa, limba).context["pagina"]]

    def test_baza_de_date_calculeaza_la_fel(self):
        for curs in ("5.09", "5.12", "4.9765"):
            with self.settings(CURS_EUR=Decimal(curs)), translation.override("en"):
                for i in Instrument.objects.annotate(pret=monede.pret_in_sql()):
                    self.assertEqual(i.pret, monede.in_moneda(i.price), f"{i.price} lei at {curs}")

    def test_filtrele_in_moneda_paginii(self):
        self.assertContains(self.pagina("/produse", "en"), "Price, €")
        self.assertContains(self.pagina("/produse", "ro"), "Preț, lei")
        # €215.91 and €903.54; the ends are included, to the cent
        self.assertEqual(self.nume("/produse?pret_min=215.91&pret_max=903.54&moneda=eur&by=price", "en"), ["Squier", "Stratocaster"])
        self.assertEqual(self.nume("/produse?pret_min=215.92&pret_max=903.53&moneda=eur&by=price", "en"), [])
        self.assertEqual(self.nume("/produse?pret_min=1099&pret_max=4599&moneda=ron&by=price", "ro"), ["Squier", "Stratocaster"])

    def test_filtrele_la_schimbarea_limbii(self):
        """The address says which currency the prices were typed in: the other language's page turns them."""
        for adresa, limba, cutii in (
            ("/produse?pret_min=100&pret_max=1000&moneda=eur&by=price", "ro", ("509", "5090")),
            ("/produse?pret_min=1000&pret_max=5090&moneda=ron&by=price", "en", ("196.46", "1000.00")),
        ):
            with self.subTest(adresa=adresa):
                aici, dincolo = self.pagina(adresa, "en" if limba == "ro" else "ro"), self.pagina(adresa, limba)
                self.assertEqual([i.name for i in aici.context["pagina"]], ["Squier", "Stratocaster"])
                self.assertEqual([i.name for i in dincolo.context["pagina"]], ["Squier", "Stratocaster"])
                self.assertEqual(tuple(dincolo.context["form"][c].value() for c in ("pret_min", "pret_max")), cutii)

    def test_adresa_spune_moneda(self):
        self.assertRedirects(self.pagina("/produse?pret_max=500"), "/produse?pret_max=500&moneda=eur", fetch_redirect_response=False)
        self.assertRedirects(self.pagina("/produse?pret_max=500&moneda=usd", "ro"), "/produse?pret_max=500&moneda=ron", fetch_redirect_response=False)
        # the form sends it every time; without a price, it means nothing
        self.assertRedirects(self.pagina("/produse?pret_min=&pret_max=&moneda=eur&nume=strat"), "/produse?nume=strat", fetch_redirect_response=False)

    def test_preturi_care_nu_sunt_numere(self):
        for scris in ("abc", "NaN", "Infinity", "1e999999", "--5"):
            with self.subTest(scris=scris):
                pagina = self.pagina(f"/produse?pret_min={scris}&moneda=ron", "en")
                self.assertEqual((pagina.status_code, list(pagina.context["form"].errors)), (200, ["pret_min"]))


@override_settings(CURS_EUR=Decimal("5.09"), STRIPE_SECRET_KEY="")
class ComenziTest(CuPreturi):
    def test_comanda_e_in_moneda_paginii(self):
        for limba, moneda, pret, total in (("en", "eur", "903.54", "1807.08"), ("ro", "ron", "4599", "9198")):
            with self.subTest(limba=limba):
                comanda = self.comanda(limba)
                self.assertEqual((comanda.limba, comanda.moneda), (limba, moneda))
                self.assertEqual(comanda.items.get().unit_price, Decimal(pret))
                self.assertEqual(comanda.total(), Decimal(total))

    def test_ramane_in_moneda_ei(self):
        """Read in the other language, or after the rate changes, it says what was paid."""
        in_euro, in_lei = self.comanda("en"), self.comanda("ro")
        with self.settings(CURS_EUR=Decimal("6")):
            for comanda, limba, total in ((in_euro, "en", "€1,807.08"), (in_euro, "ro", "1.807,08 €"),
                                          (in_lei, "ro", "9.198 lei"), (in_lei, "en", "9,198 lei")):
                with self.subTest(total=total):
                    self.assertContains(self.pagina(f"/comanda/{comanda.cod}", limba), total)
                    self.assertContains(self.pagina(f"/comanda/{comanda.cod}/anuleaza", limba), total.split(" ")[0])

    def test_emailurile_chitanta_si_factura(self):
        comanda = self.comanda("en")
        self.assertIn("You'll pay the courier €1,807.08 in cash when it arrives.", mail.outbox[0].body)
        self.assertIn("2 × Stratocaster: €1,807.08", mail.outbox[0].body)
        with patch.object(facturi, "_p", wraps=facturi._p) as scris:  # every text the PDF gets
            facturi.pdf_factura(comanda)
        self.assertIn("€903.54", [apel.args[0] for apel in scris.call_args_list])
        livrare.avanseaza(comanda, comanda.confirmed_at + timedelta(days=10))  # delivered, and paid to the courier
        chitanta = self.pagina(f"/comanda/{comanda.cod}/chitanta", "en")
        for text in ("€903.54", "€0", "€1,807.08"):
            self.assertContains(chitanta, text)
        self.assertNotContains(chitanta, " lei")

    def test_baza_de_date_accepta_doar_cele_doua(self):
        comanda = self.comanda("en")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.filter(pk=comanda.pk).update(moneda="usd")

    def test_newsletterul_in_moneda_cititorului(self):
        for nume, limba in (("ana", "ro"), ("ion", "en")):
            cont = get_user_model().objects.create_user(nume, f"{nume}@example.com", "parola-lunga-123", limba=limba)
            get_user_model().objects.filter(pk=cont.pk).update(date_joined=timezone.now() - timedelta(days=30))
        taskuri.trimite_newsletter()
        corpuri = {m.to[0]: m.body for m in mail.outbox}
        self.assertRegex(corpuri["ana@example.com"], r"\d lei")
        self.assertNotIn("€", corpuri["ana@example.com"])
        self.assertRegex(corpuri["ion@example.com"], r"€\d")
        self.assertNotIn(" lei", corpuri["ion@example.com"])


@override_settings(CURS_EUR=Decimal("5.09"), STRIPE_SECRET_KEY="")
class AdministrareTest(CuPreturi):
    """The admin has the database's prices, in lei in both languages, and says so."""

    def setUp(self):
        sef = get_user_model().objects.create_superuser("sef", "sef@example.com", "parola-lunga-123")
        sef.groups.add(Group.objects.get(name="Administratori_produse"))
        self.client.force_login(sef)

    def test_listele(self):
        self.assertContains(self.pagina("/admin/instruments/instrument/", "en"), "4,599 lei")
        self.assertContains(self.pagina("/admin/instruments/service/", "en"), "150 lei")
        comanda = self.comanda("en")
        lista = self.pagina("/admin/instruments/order/", "ro")
        self.assertContains(lista, "1.807,08 €")  # an order, in its own
        # its currency can't be changed under the prices; on a new one, added by hand, it can be chosen
        self.assertNotContains(self.pagina(f"/admin/instruments/order/{comanda.pk}/change/", "en"), 'name="moneda"')
        self.assertContains(self.pagina("/admin/instruments/order/add/", "en"), 'name="moneda"')

    def test_un_instrument_nou_cu_pretul_in_euro(self):
        self.assertContains(self.pagina("/produse/adauga", "en"), "Purchase price (€)")
        date_ = {"name": "Jaguar", "description": "Short scale.", "category": self.strat.category_id, "brand": self.strat.brand_id,
                 "condition": "new", "distributor": self.strat.distributor_id, "stock": "2", "tags": "", "pret_achizitie": "600", "adaos": "25"}
        self.trimite("/produse/adauga", date_)
        jaguar = Instrument.objects.get(name="Jaguar")
        self.assertEqual(jaguar.price, 3819)  # 600 × 5.09 = 3054 lei, + 25% = 3817.50, ending in 9
        self.assertContains(self.pagina(jaguar.get_absolute_url(), "en"), "Jaguar is in the shop, at €750.29.")
