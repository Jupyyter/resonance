"""Cancelling, sending back and getting the money back: all by the customer, with no one in the
shop approving it. Run with the others: python manage.py test instruments

Stripe never answers here: plati.ramburseaza is replaced (patch) by a function that answers
like Stripe would, or fails like it can.
"""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import stripe
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from . import livrare
from .comenzi import confirma
from .cos import plaseaza_comanda
from .models import Brand, Category, Distributor, Instrument, Order
from .tests_livrare import cos_cu
from .validatori import iban_valid

RAMBURSARE = SimpleNamespace(id="re_1", status="succeeded")


@override_settings(STRIPE_SECRET_KEY="sk_test_fals", DELIVERY_SECONDS_PER_HOUR=60)
class AnulareReturTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.chitara = Instrument.objects.create(name="Stratocaster", description="Plays.", price=4599, stock=5,
                                                category=categorie, brand=brand, distributor=distribuitor)

    def comanda(self, cu_cardul=False):
        """A confirmed order, by courier: in cash, or paid by card on Stripe."""
        comanda = plaseaza_comanda(
            cos_cu(self.chitara), email="maria@example.com", nume="Maria Ionescu", telefon="0721 000 111", curier=True,
            plata="card" if cu_cardul else "cash_on_delivery", strada="Strada Florilor 12", oras="Iași", judet="Iași",
        )
        if cu_cardul:
            acum = timezone.now()
            Order.objects.filter(pk=comanda.pk).update(status="processing", confirmed_at=acum, paid_at=acum,
                                                       stripe_payment="pi_1", card="Visa •••• 4242")
            comanda.refresh_from_db()
        confirma(comanda)
        comanda.refresh_from_db()
        return comanda

    def livreaza(self, comanda):
        livrare.avanseaza(comanda, comanda.confirmed_at + timedelta(seconds=40 * 60))
        self.assertEqual(comanda.status, "delivered")

    def stoc(self):
        self.chitara.refresh_from_db()
        return self.chitara.stock

    # ---------- cancelling, before it leaves ----------

    def test_anulare_inainte_de_plecare_ramburs(self):
        comanda = self.comanda()
        self.assertEqual(self.stoc(), 4)
        pagina = self.client.get(f"/comanda/{comanda.cod}/anuleaza")
        self.assertContains(pagina, "Nothing has been charged, and nothing will be.")
        self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma")
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, self.stoc()), ("cancelled", 5))
        self.assertEqual(mail.outbox[-1].subject, f"Order {comanda.numar} is cancelled")
        self.assertIn("Nothing was charged.", mail.outbox[-1].body)
        self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma")  # twice: the stock comes back once
        self.assertEqual(self.stoc(), 5)

    @patch("instruments.plati.ramburseaza", return_value=RAMBURSARE)
    def test_anulare_platita_cu_cardul(self, ramburseaza):
        comanda = self.comanda(cu_cardul=True)
        self.assertContains(self.client.get(f"/comanda/{comanda.cod}/anuleaza"), "Cancel and refund 4,599 lei")
        raspuns = self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma", follow=True)
        self.assertContains(raspuns, "4,599 lei are on their way back to your card")
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, comanda.refund_id, comanda.refund_status), ("refunded", "re_1", "succeeded"))
        self.assertEqual(self.stoc(), 5)
        self.assertEqual(ramburseaza.call_count, 1)
        self.assertIn("Visa •••• 4242", mail.outbox[-1].body)
        self.assertIn("Refund sent to Visa •••• 4242", raspuns.content.decode())  # on its journey

    @patch("instruments.plati.ramburseaza", side_effect=stripe.APIConnectionError("no network"))
    def test_stripe_nu_raspunde_la_anulare(self, ramburseaza):
        comanda = self.comanda(cu_cardul=True)
        raspuns = self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma", follow=True)
        self.assertContains(raspuns, "the order wasn&#x27;t cancelled")
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, self.stoc()), ("processing", 4))  # nothing changed
        self.assertFalse(comanda.events.filter(step="anulata").exists())

    def test_dupa_plecare_nu_se_mai_anuleaza(self):
        comanda = self.comanda()
        livrare.avanseaza(comanda, comanda.confirmed_at + timedelta(seconds=7 * 60))
        raspuns = self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma", follow=True)
        self.assertContains(raspuns, "has left the shop")
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "shipped")

    # ---------- sending it back, after it arrives ----------

    @patch("instruments.plati.ramburseaza", return_value=RAMBURSARE)
    def test_retur_platit_cu_cardul(self, ramburseaza):
        comanda = self.comanda(cu_cardul=True)
        self.livreaza(comanda)
        pagina = self.client.get(f"/comanda/{comanda.cod}/retur")
        self.assertContains(pagina, "I changed my mind")
        self.assertNotContains(pagina, 'name="iban"')  # the card gets it back

        self.client.post(f"/comanda/{comanda.cod}/retur", {"motiv": "damaged", "detalii": "A crack in the neck."})
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "returning")
        self.assertEqual(comanda.return_reason, "It arrived damaged: A crack in the neck.")
        self.assertEqual(mail.outbox[-1].subject, f"Return of order {comanda.numar}")
        self.assertEqual(self.stoc(), 4)  # still with the customer

        livrare.avanseaza(comanda, comanda.return_started_at + timedelta(seconds=27 * 60))
        self.assertEqual((comanda.status, comanda.refund_id), ("refunded", "re_1"))
        self.assertEqual(self.stoc(), 5)  # back on sale
        self.assertEqual(ramburseaza.call_count, 1)
        self.assertEqual(mail.outbox[-1].subject, f"Refund for order {comanda.numar}")
        self.assertIn("back to your card (Visa •••• 4242)", mail.outbox[-1].body)
        # its page shows both journeys: there, and back
        pagina = self.client.get(f"/comanda/{comanda.cod}").content.decode()
        self.assertIn("Delivered", pagina)
        self.assertIn("Back in our workshop and checked", pagina)

    def test_retur_ramburs_cere_iban(self):
        comanda = self.comanda()
        self.livreaza(comanda)
        self.assertContains(self.client.post(f"/comanda/{comanda.cod}/retur", {"motiv": "changed_mind"}), "Add the IBAN")
        self.assertContains(self.client.post(f"/comanda/{comanda.cod}/retur", {"motiv": "changed_mind", "iban": "RO49 AAAA 1B31 0075 9384 0001"}), "typo")
        self.client.post(f"/comanda/{comanda.cod}/retur", {"motiv": "changed_mind", "iban": "ro49 aaaa 1b31 0075 9384 0000"})
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, comanda.refund_iban), ("returning", "RO49AAAA1B31007593840000"))
        livrare.avanseaza(comanda, comanda.return_started_at + timedelta(seconds=27 * 60))
        self.assertEqual(comanda.status, "refunded")
        self.assertEqual(comanda.refund_id, "")  # no card: a bank transfer
        self.assertIn("by bank transfer to RO49 •••• 0000", mail.outbox[-1].body)

    def test_retur_stripe_cade_si_se_reincearca(self):
        comanda = self.comanda(cu_cardul=True)
        self.livreaza(comanda)
        self.client.post(f"/comanda/{comanda.cod}/retur", {"motiv": "changed_mind"})
        comanda.refresh_from_db()
        mai_tarziu = comanda.return_started_at + timedelta(seconds=27 * 60)
        with patch("instruments.plati.ramburseaza", side_effect=stripe.APIConnectionError("no network")):
            livrare.avanseaza(comanda, mai_tarziu)
        self.assertEqual(comanda.status, "returning")  # the refund step waits
        self.assertFalse(comanda.events.filter(step="rambursata").exists())
        with patch("instruments.plati.ramburseaza", return_value=RAMBURSARE):
            livrare.avanseaza(comanda, mai_tarziu)
        self.assertEqual(comanda.status, "refunded")

    def test_termenul_de_retur(self):
        comanda = self.comanda()
        self.livreaza(comanda)
        Order.objects.filter(pk=comanda.pk).update(delivered_at=timezone.now() - timedelta(days=31))
        raspuns = self.client.get(f"/comanda/{comanda.cod}/retur", follow=True)
        self.assertContains(raspuns, "The time to send this order back has passed")
        self.assertNotContains(raspuns, "Send it back</a>")

    # ---------- the receipt ----------

    def test_chitanta(self):
        comanda = self.comanda(cu_cardul=True)
        pagina = self.client.get(f"/comanda/{comanda.cod}/chitanta")
        self.assertContains(pagina, "Receipt")
        self.assertContains(pagina, "Visa •••• 4242")
        neplatita = self.comanda()
        self.assertEqual(self.client.get(f"/comanda/{neplatita.cod}/chitanta").status_code, 404)  # cash: not paid yet


class IbanTest(SimpleTestCase):
    def test_iban(self):
        iban_valid("RO49 AAAA 1B31 0075 9384 0000")
        iban_valid("DE89 3704 0044 0532 0130 00")
        for gresit, mesaj in [("RO49 AAAA 1B31 0075 9384 0001", "typo"), ("RO49 AAAA 1B31", "24 characters"),
                              ("not an iban", "as it is on your bank statement")]:
            with self.subTest(gresit), self.assertRaisesMessage(ValidationError, mesaj):
                iban_valid(gresit)
