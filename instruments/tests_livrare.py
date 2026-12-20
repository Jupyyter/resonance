"""The delivery's journey (livrare.py): its route, how long it takes, its steps as time passes, its
emails, the order's page that follows it, and the background loop. Run with the others:
python manage.py test instruments

Nobody waits two days for these: avanseaza(comanda, acum=...) is asked "what has happened by then?",
and ceas() sets the site's clock to a day and an hour, where they matter.
"""
from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from . import fundal, livrare
from .comenzi import confirma
from .cos import Cos, plaseaza_comanda
from .models import Brand, Category, Distributor, Instrument, Order
from .templatetags.comenzi_extra import estimat


class Sesiune(dict):
    modified = False


def cos_cu(instrument, cantitate=1):
    return Cos(type("Cerere", (), {"session": Sesiune(cos={str(instrument.pk): cantitate})})())


def pasul(comanda, cheie):
    """When one step of the order's journey comes."""
    return next(livrare.momentul(comanda, p) for p in livrare.plan(comanda) if p.cheie == cheie)


def moment(scris):
    """ "2026-12-16 11:00", in the shop's time zone."""
    return timezone.make_aware(datetime.fromisoformat(scris))


def ceas(scris):
    """with ceas("2026-12-16 11:00"): the site believes that's the time."""
    return patch("django.utils.timezone.now", return_value=moment(scris))


@override_settings(STRIPE_SECRET_KEY="", DELIVERY_SPEED=1)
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

    # ---------- how long it takes ----------

    def test_cat_dureaza(self):
        """One or two working days: by 14:00 on a working day, the next one. The weekends and the
        public holidays don't count."""
        for comandata, pleaca, ajunge in [
            ("2026-12-16 11:00", "2026-12-16", "2026-12-17"),  # a Wednesday morning
            ("2026-12-16 14:00", "2026-12-16", "2026-12-17"),
            ("2026-12-16 14:01", "2026-12-17", "2026-12-18"),  # ready a minute after the courier left
            ("2026-12-18 15:00", "2026-12-21", "2026-12-22"),  # Friday afternoon
            ("2026-12-19 12:00", "2026-12-21", "2026-12-22"),  # Saturday: the shop works, the courier doesn't
            ("2026-12-20 23:30", "2026-12-21", "2026-12-22"),  # Sunday night
            ("2026-12-24 12:00", "2026-12-24", "2026-12-28"),  # Christmas Eve, a Thursday
            ("2026-07-31 14:30", "2026-08-03", "2026-08-04"),  # in summer time
        ]:
            with self.subTest(comandata=comandata):
                comanda = Order(numar="RES-1", delivery_city="Dej", delivery_county="Cluj", confirmed_at=moment(comandata))
                cand = {p.cheie: timezone.localtime(livrare.momentul(comanda, p)) for p in livrare.plan(comanda)}
                self.assertEqual([str(cand[c].date()) for c in ("predata", "livrata")], [pleaca, ajunge])
                self.assertEqual(cand["predata"].hour, 17)
                self.assertIn(cand["livrata"].hour, range(10, 17))

    def test_la_orice_ora(self):
        """Ordered at any hour, over the holidays and in a plain week: the steps are in order, each
        when someone is there to do it, and the same whenever they're asked for."""
        lucratoare = lambda zi, zile: zi.weekday() in zile and (zi.month, zi.day) not in livrare.SARBATORI
        for inceput in ("2026-12-21 00:30", "2027-05-31 00:30"):
            for ore in range(24 * 14):
                date_ = {"numar": f"RES-{ore}", "delivery_city": "Dej", "delivery_county": "Cluj"}
                la = moment(inceput) + timedelta(hours=ore)
                comanda = Order(confirmed_at=la, **date_)
                pasi = livrare.plan(comanda)
                with self.subTest(la=str(la)):
                    self.assertEqual(pasi, livrare.plan(comanda))
                    self.assertEqual([p.cand for p in pasi], sorted(p.cand for p in pasi))
                    self.assertLess(pasi[-1].cand - la, timedelta(days=8))
                    for pas in pasi[2:]:
                        if pas.cheie != "hub_regional":  # the lorries drive on a Friday night too
                            self.assertTrue(lucratoare(pas.cand.date(), range(5)), pas)
                    gata = livrare.plan(Order(confirmed_at=la, by_courier=False, **date_))[-1].cand
                    self.assertTrue(lucratoare(gata.date(), range(6)) and 10 <= gata.hour <= 19, gata)
                    retur = livrare.plan(Order(confirmed_at=la, return_started_at=la, **date_))
                    self.assertEqual([p.cand for p in retur], sorted(p.cand for p in retur))
                    self.assertGreater(retur[-1].cand - la, timedelta(days=1))

    def test_grabita_pentru_o_prezentare(self):
        with ceas("2026-12-16 11:00"):
            comanda = self.comanda()
            adevarat = livrare.estimare(comanda) - comanda.confirmed_at
            with self.settings(DELIVERY_SPEED=600):
                self.assertEqual(livrare.estimare(comanda), comanda.confirmed_at + adevarat / 600)
                self.assertLess(adevarat / 600, timedelta(minutes=4))
                self.assertEqual(fundal.pauza(), 3)
                pagina = self.client.get(f"/comanda/{comanda.cod}")
                self.assertContains(pagina, "Arrives today, 11:0")
                self.assertContains(pagina, "deliveries go 600 times faster here")
                self.assertContains(pagina, 'data-secunde="5"')
        self.assertEqual(fundal.pauza(), 30)

    # ---------- step by step ----------

    def test_pas_cu_pas(self):
        comanda = self.comanda()
        # lab 10: the invoice follows the confirmation, in its own email, with the PDF
        self.assertEqual(self.subiecte(), [f"Order {comanda.numar} is confirmed", f"Your invoice for order {comanda.numar}"])
        self.assertEqual(mail.outbox[1].attachments[0].mimetype, "application/pdf")
        self.assertEqual(list(comanda.events.values_list("step", flat=True)), ["confirmata"])

        livrare.avanseaza(comanda, pasul(comanda, "predata") - timedelta(seconds=1))
        self.assertEqual((comanda.status, comanda.events.count()), ("processing", 2))  # only set up in the workshop
        livrare.avanseaza(comanda, pasul(comanda, "predata"))
        self.assertEqual(comanda.status, "shipped")
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} is on its way")

        livrare.avanseaza(comanda, pasul(comanda, "in_livrare"))
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} arrives today")
        self.assertIn("Have €903.54 ready for the courier", mail.outbox[-1].body)

        livrare.avanseaza(comanda, pasul(comanda, "livrata"))
        self.assertEqual(comanda.status, "delivered")
        self.assertIsNotNone(comanda.delivered_at)
        self.assertIsNotNone(comanda.paid_at)  # cash: paid to the courier on delivery
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} was delivered")
        self.assertEqual(comanda.events.count(), 8)
        self.assertTrue(comanda.se_poate_returna)

    def test_recuperarea_trimite_un_singur_email(self):
        # nobody looked for days: every step is written, but only the last email goes
        comanda = self.comanda()
        livrare.avanseaza(comanda, comanda.confirmed_at + timedelta(days=10))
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
        acum = pasul(comanda, "hub")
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
        livrare.avanseaza(comanda, pasul(comanda, "gata"))
        self.assertEqual(comanda.status, "ready")
        self.assertEqual(self.subiecte()[-1], f"Order {comanda.numar} is ready to collect")
        self.assertTrue(comanda.se_poate_anula)  # not collected yet

    def test_estimare_si_traseu(self):
        comanda = self.comanda()
        self.assertEqual(livrare.estimare(comanda), pasul(comanda, "livrata"))
        traseu = livrare.traseu(comanda)
        self.assertEqual(len(traseu), 8)
        self.assertEqual([r["gata"] for r in traseu[:2]], [True, False])
        self.assertEqual([t for t, _ in livrare.repere(comanda)],
                         ["Order confirmed", "Packed and handed to the courier", "Out for delivery", "Delivered"])

    def test_cum_se_scrie_estimarea(self):
        """The day: nobody can tell a courier's minute. On a page also "today" and "tomorrow", but not
        in an email, which may be read later. What's collected from the shop has its hour."""
        with ceas("2026-12-16 11:00"):
            comanda = self.comanda()
        self.assertIn("It should arrive Thursday 17 December.", mail.outbox[0].body)
        for acum, cand in (("2026-12-15 11:00", "Thursday 17 December"), ("2026-12-16 11:00", "tomorrow"),
                           ("2026-12-17 08:00", "today"), ("2026-12-19 08:00", "today")):
            with self.subTest(acum=acum), ceas(acum):
                self.assertEqual(estimat(livrare.estimare(comanda)), cand)
        livrare.avanseaza(comanda, pasul(comanda, "predata"))
        self.assertIn("handed your order to the courier. It should arrive Thursday 17 December.", mail.outbox[-1].body)
        with ceas("2026-12-16 11:00"):
            din_magazin = plaseaza_comanda(cos_cu(self.chitara), email="ana@example.com", nume="Ana Pop", telefon="0721 000 000",
                                           curier=False, plata="card")
            Order.objects.filter(pk=din_magazin.pk).update(status="processing", confirmed_at=timezone.now(), paid_at=timezone.now())
            din_magazin.refresh_from_db()
            confirma(din_magazin)
            self.assertIn("It should be ready to collect today, 15:00.", mail.outbox[-2].body)
            self.assertContains(self.client.get(f"/comanda/{din_magazin.cod}"), "Ready to collect by today, 15:00")

    def test_intrebarile_spun_la_fel(self):
        """What the questions page promises is what the journeys do (test_cat_dureaza)."""
        self.assertContains(self.client.get("/faq"), "order by 14:00 on a working day, and it arrives on the next one")
        self.assertContains(self.client.get("/faq"), "ready 4 working hours after you order")
        # and the workshop's hours are the shop's, the ones in the footer
        self.assertIn(f"{livrare.ATELIER_DE_LA}:00 to {livrare.ATELIER_PANA_LA}:00", settings.COMPANY_INFO["opening_hours"])

    def test_pagina_instrumentului_spune_cand_ajunge(self):
        for acum, cand in (("2026-12-16 11:00", "Arrives tomorrow"), ("2026-12-16 15:00", "Arrives Friday 18 December")):
            with self.subTest(acum=acum), ceas(acum):
                self.assertContains(self.client.get(f"/produse/{self.chitara.pk}"), f"<small>{cand}</small>")
        self.assertEqual(Order.objects.count(), 0)  # it only works it out

    # ---------- the order's page follows it ----------

    def test_pagina_aduce_traseul_la_zi(self):
        with ceas("2026-12-16 11:00"):
            comanda = self.comanda()
            pagina = self.client.get(f"/comanda/{comanda.cod}")
            self.assertContains(pagina, "Arrives tomorrow")
            self.assertContains(pagina, "expected today", count=3)  # the workshop, the courier, its sorting hub
            self.assertContains(pagina, "expected tomorrow", count=4)
            self.assertContains(pagina, 'data-secunde="60"')
            self.assertContains(pagina, "This list updates by itself.")
            self.assertNotContains(pagina, "times faster")
        with ceas("2026-12-16 22:00"):  # that night: the page catches up when it's opened
            pagina = self.client.get(f"/comanda/{comanda.cod}")
            self.assertContains(pagina, "On its way")
            self.assertContains(pagina, "At the courier&#x27;s sorting hub")
            self.assertNotContains(pagina, "expected today")
            self.assertContains(pagina, "expected tomorrow", count=4)  # the steps still to come
            self.assertContains(pagina, "js/comanda-live.js")
            # what the page's script asks for: only the journey, and it isn't logged as a visit
            parte = self.client.get(f"/comanda/{comanda.cod}?parte=urmarire", headers={"X-Requested-With": "fetch"})
            self.assertNotContains(parte, "<html")
            self.assertContains(parte, 'data-stare="shipped"')

    def test_comanda_livrata_nu_mai_cere_actualizari(self):
        comanda = self.comanda()
        livrare.avanseaza(comanda, pasul(comanda, "livrata"))
        pagina = self.client.get(f"/comanda/{comanda.cod}")
        self.assertNotContains(pagina, "js/comanda-live.js")
        self.assertContains(pagina, "Send it back")

    # ---------- the background loop ----------

    def test_bucla_de_fundal(self):
        comanda = self.comanda()
        self.assertEqual(fundal.o_tura(), (0, 0))  # only just confirmed
        Order.objects.filter(pk=comanda.pk).update(confirmed_at=timezone.now() - timedelta(days=10))
        pasi, platite = fundal.o_tura()
        self.assertEqual((pasi, platite), (7, 0))
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "delivered")

    def test_comanda_livrari(self):
        iesire = StringIO()
        call_command("livrari", "--o-data", stdout=iesire)
        self.assertIn("Steps written: 0", iesire.getvalue())
