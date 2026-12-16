"""The delivery's journey (livrare.py): its route, its steps as time passes, its emails, the
order's page that follows it, and the background loop. Run with the others: python manage.py test instruments

Time is moved by hand: avanseaza(comanda, acum=...) is asked "what has happened by then?". One
hour of a delivery lasts 60 seconds here (DELIVERY_SECONDS_PER_HOUR=60).
"""
from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from . import fundal, livrare
from .comenzi import confirma
from .cos import Cos, plaseaza_comanda
from .models import Brand, Category, Distributor, Instrument, Order


class Sesiune(dict):
    modified = False


def cos_cu(instrument, cantitate=1):
    return Cos(type("Cerere", (), {"session": Sesiune(cos={str(instrument.pk): cantitate})})())


@override_settings(STRIPE_SECRET_KEY="", DELIVERY_SECONDS_PER_HOUR=60)
class LivrareTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.chitara = Instrument.objects.create(name="Stratocaster", description="Plays.", price=4599, stock=5,
                                                category=categorie, brand=brand, distributor=distribuitor)

    def comanda(self, oras="Cluj-Napoca", judet="Cluj", **altele):
        """A cash-on-delivery order, confirmed: the journey starts."""
        date_ = {"email": "maria@example.com", "nume": "Maria Ionescu", "telefon": "0721 000 111", "curier": True,
                 "plata": "cash_on_delivery", "strada": "Strada Florilor 12", "oras": oras, "judet": judet, **altele}
        comanda = plaseaza_comanda(cos_cu(self.chitara), **date_)
        confirma(comanda)
        comanda.refresh_from_db()
        return comanda

    def la(self, comanda, ore):
        """The moment `ore` hours of the delivery after its confirmation (and a second)."""
        return comanda.confirmed_at + timedelta(seconds=ore * 60 + 1)

    def subiecte(self):
        return [m.subject for m in mail.outbox]

    # ---------- the route ----------

    def test_traseul_prin_cluj(self):
        pasi = {p.cheie: p.loc for p in livrare.plan(self.comanda())}
        self.assertEqual(list(pasi), ["confirmata", "atelier", "predata", "hub", "hub_regional", "depozit", "in_livrare", "livrata"])
        self.assertEqual((pasi["hub_regional"], pasi["depozit"], pasi["livrata"]), ("Cluj-Napoca", "Cluj-Napoca", "Cluj-Napoca"))

    def test_traseul_in_bucuresti_si_ilfov(self):
        bucuresti = [p.cheie for p in livrare.plan(self.comanda(oras="București", judet="București"))]
        self.assertNotIn("hub_regional", bucuresti)  # straight from the Bucharest hub
        self.assertNotIn("depozit", bucuresti)
        ilfov = {p.cheie: p.loc for p in livrare.plan(self.comanda(oras="Voluntari", judet="Ilfov"))}
        self.assertNotIn("hub_regional", ilfov)
        self.assertEqual(ilfov["depozit"], "Buftea")

    def test_fiecare_judet_are_resedinta(self):
        from .validatori import JUDETE

        self.assertEqual(set(livrare.RESEDINTE), set(JUDETE))
        self.assertEqual(set(livrare.HUB_JUDET) | {"București", "Ilfov"}, set(JUDETE))

    # ---------- step by step ----------

    def test_pas_cu_pas(self):
        comanda = self.comanda()
        # lab 10: the invoice follows the confirmation, in its own email, with the PDF
        self.assertEqual(self.subiecte(), [f"Order {comanda.numar} is confirmed", f"Your invoice for order {comanda.numar}"])
        self.assertEqual(mail.outbox[1].attachments[0].mimetype, "application/pdf")
        self.assertEqual(list(comanda.events.values_list("step", flat=True)), ["confirmata"])

        livrare.avanseaza(comanda, self.la(comanda, 6))
        self.assertEqual(comanda.status, "shipped")
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} is on its way")

        livrare.avanseaza(comanda, self.la(comanda, 36))
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} arrives today")
        self.assertIn("Have 4,599 lei ready for the courier", mail.outbox[-1].body)

        livrare.avanseaza(comanda, self.la(comanda, 38))
        self.assertEqual(comanda.status, "delivered")
        self.assertIsNotNone(comanda.delivered_at)
        self.assertIsNotNone(comanda.paid_at)  # cash: paid to the courier on delivery
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} was delivered")
        self.assertEqual(comanda.events.count(), 8)
        self.assertTrue(comanda.se_poate_returna)

    def test_recuperarea_trimite_un_singur_email(self):
        # nobody looked for two days: every step is written, but only the last email goes
        comanda = self.comanda()
        livrare.avanseaza(comanda, self.la(comanda, 50))
        self.assertEqual(comanda.status, "delivered")
        self.assertEqual(self.subiecte(), [
            f"Order {comanda.numar} is confirmed", f"Your invoice for order {comanda.numar}", f"Order {comanda.numar} was delivered",
        ])
        # each step at its own moment, not all at the moment of catching up
        momente = list(comanda.events.values_list("happened_at", flat=True))
        self.assertEqual(momente, sorted(momente))
        self.assertLess(momente[1], momente[-1])

    def test_de_doua_ori_nu_dubleaza(self):
        comanda = self.comanda()
        acum = self.la(comanda, 10)
        livrare.avanseaza(comanda, acum)
        livrare.avanseaza(comanda, acum)
        self.assertEqual(comanda.events.count(), 4)
        self.assertEqual(len(mail.outbox), 3)  # confirmed, its invoice, the step it reached

    def test_ridicare_din_magazin(self):
        comanda = plaseaza_comanda(cos_cu(self.chitara), email="ana@example.com", nume="Ana Pop", telefon="0721 000 000",
                                   curier=False, plata="card")
        Order.objects.filter(pk=comanda.pk).update(status="processing", confirmed_at=timezone.now(), paid_at=timezone.now())
        comanda.refresh_from_db()
        confirma(comanda)
        livrare.avanseaza(comanda, self.la(comanda, 5))
        self.assertEqual(comanda.status, "ready")
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} is ready to collect")
        self.assertTrue(comanda.se_poate_anula)  # not collected yet

    def test_estimare_si_traseu(self):
        comanda = self.comanda()
        self.assertEqual(livrare.estimare(comanda), comanda.confirmed_at + timedelta(seconds=38 * 60))
        traseu = livrare.traseu(comanda)
        self.assertEqual(len(traseu), 8)
        self.assertEqual([r["gata"] for r in traseu[:2]], [True, False])
        self.assertEqual([t for t, _ in livrare.repere(comanda)],
                         ["Order confirmed", "Packed and handed to the courier", "Out for delivery", "Delivered"])

    # ---------- the order's page follows it ----------

    def test_pagina_aduce_traseul_la_zi(self):
        comanda = self.comanda()
        # seven hours of the delivery ago: the page catches up when it's opened
        Order.objects.filter(pk=comanda.pk).update(confirmed_at=timezone.now() - timedelta(seconds=7 * 60))
        pagina = self.client.get(f"/comanda/{comanda.cod}")
        self.assertContains(pagina, "On its way")
        self.assertContains(pagina, "At the courier&#x27;s sorting hub")
        self.assertContains(pagina, "expected")  # the steps still to come
        self.assertContains(pagina, "js/comanda-live.js")
        # what the page's script asks for: only the journey, and it isn't logged as a visit
        parte = self.client.get(f"/comanda/{comanda.cod}?parte=urmarire", headers={"X-Requested-With": "fetch"})
        self.assertNotContains(parte, "<html")
        self.assertContains(parte, 'data-stare="shipped"')

    def test_comanda_livrata_nu_mai_cere_actualizari(self):
        comanda = self.comanda()
        livrare.avanseaza(comanda, self.la(comanda, 40))
        pagina = self.client.get(f"/comanda/{comanda.cod}")
        self.assertNotContains(pagina, "js/comanda-live.js")
        self.assertContains(pagina, "Send it back")

    # ---------- the background loop ----------

    def test_bucla_de_fundal(self):
        comanda = self.comanda()
        Order.objects.filter(pk=comanda.pk).update(confirmed_at=timezone.now() - timedelta(seconds=40 * 60))
        pasi, platite = fundal.o_tura()
        self.assertEqual((pasi, platite), (7, 0))
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "delivered")

    def test_comanda_livrari(self):
        iesire = StringIO()
        call_command("livrari", "--o-data", stdout=iesire)
        self.assertIn("Steps written: 0", iesire.getvalue())
