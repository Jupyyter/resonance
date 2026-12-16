"""Lab 10: the invoice (facturi.py). The cart in the browser and "Cumpără" are in tests_cos.py.
Run with the others:  python manage.py test instruments
"""
import shutil
import tempfile
from pathlib import Path

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from . import facturi
from .comenzi import confirma
from .models import Brand, Category, Distributor, Instrument, Order, OrderItem, User


@override_settings(STRIPE_SECRET_KEY="", ADMINS=["admin@resonance.example"])
class FacturaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        categorie = Category.objects.create(name="Guitars", description="Strings.", icon="guitar")
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.chitara = Instrument.objects.create(
            name="Stratocaster", description="Alder body.", price=4599, stock=5, category=categorie,
            brand=brand, distributor=distribuitor, materials=["alder"],
        )
        cls.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Ștefănescu")

    def setUp(self):
        self.dosar = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dosar)
        rama = override_settings(FACTURI_DOSAR=self.dosar)
        rama.enable()
        self.addCleanup(rama.disable)

    def comanda(self, utilizator=None, cantitate=2):
        comanda = Order.objects.create(user=utilizator, email="ana@example.com", full_name="Ana Ștefănescu", by_courier=False)
        OrderItem.objects.create(order=comanda, instrument=self.chitara, quantity=cantitate, unit_price=self.chitara.price)
        return comanda

    def test_pdf(self):
        pdf = facturi.pdf_factura(self.comanda(self.ana))
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 5000)

    def test_dosarul_si_numele(self):
        cale = facturi.trimite_factura(self.comanda(self.ana))
        # temporar-facturi/<username>/factura-<seconds since 1 January 1970>.pdf
        self.assertEqual(cale.parent, self.dosar / "ana")
        self.assertRegex(cale.name, r"^factura-\d{10}\.pdf$")
        a_doua = facturi.trimite_factura(self.comanda(self.ana))
        self.assertNotEqual(cale, a_doua)  # the same second: the next one
        # a guest's order: its own folder
        self.assertEqual(facturi.trimite_factura(self.comanda()).parent, self.dosar / "oaspeti")

    def test_emailul_are_factura(self):
        comanda = self.comanda(self.ana)
        cale = facturi.trimite_factura(comanda)
        email = mail.outbox[-1]
        self.assertEqual((email.to, email.subject), (["ana@example.com"], f"Your invoice for order {comanda.numar}"))
        nume, continut, tip = email.attachments[0]
        self.assertEqual((nume, tip), (cale.name, "application/pdf"))
        self.assertEqual(continut, cale.read_bytes())

    def test_la_confirmare_o_singura_data(self):
        # an order paid on delivery is confirmed at once: the invoice goes with the confirmation
        comanda = self.comanda(self.ana)
        Order.objects.filter(pk=comanda.pk).update(status="processing", confirmed_at=timezone.now())
        comanda.refresh_from_db()
        confirma(comanda)
        confirma(comanda)  # twice (a reload): one invoice
        facturile = list((self.dosar / "ana").glob("factura-*.pdf"))
        self.assertEqual(len(facturile), 1)
        self.assertEqual([m.subject for m in mail.outbox].count(f"Your invoice for order {comanda.numar}"), 1)
