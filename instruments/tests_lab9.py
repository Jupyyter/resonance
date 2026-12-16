"""Lab 9: the sitemap, the scheduled tasks, the visits in the database and their archive, and the
missing details. Run with the others:  python manage.py test instruments
"""
import datetime
import json
import random
import shutil
import tempfile
import uuid
import zipfile
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from . import programare, taskuri
from .grupuri import PRODUSE
from .models import Accesare, Address, Brand, Category, Distributor, Instrument, Order, OrderItem, Profile, User


def instrument(nume, pret=1000, stoc=5, **altele):
    categorie, _ = Category.objects.get_or_create(name="Guitars", defaults={"description": "Strings.", "icon": "guitar"})
    brand, _ = Brand.objects.get_or_create(name="Fender", defaults={"country": "USA"})
    distribuitor, _ = Distributor.objects.get_or_create(name="Test SRL", defaults={"email": "t@example.com"})
    return Instrument.objects.create(name=nume, description="Plays.", price=pret, stock=stoc, category=categorie,
                                     brand=brand, distributor=distribuitor, **altele)


# ---------- task 2: the sitemap ----------

class SitemapTest(TestCase):
    def test_sitemap(self):
        chitara = instrument("Stratocaster")
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn(f"<loc>http://testserver/produse/{chitara.pk}</loc>", xml)  # GenericSitemap, with its date
        self.assertIn(f"<lastmod>{chitara.date_added:%Y-%m-%d}</lastmod>", xml)
        self.assertIn("<loc>http://testserver/categorii/Guitars</loc>", xml)
        self.assertIn(f"<loc>http://testserver/branduri/{chitara.brand.pk}</loc>", xml)
        for pagina in ("/produse", "/despre", "/faq", "/contact", "/urmarire"):
            self.assertIn(f"<loc>http://testserver{pagina}</loc>", xml)
        # not the pages that depend on who's logged in, or are for the staff
        for pagina in ("/info", "/log", "/cos_virtual", "/profil", "/login"):
            self.assertNotIn(f"<loc>http://testserver{pagina}</loc>", xml)

    def test_robots_si_pagina_brandului(self):
        self.assertIn("Sitemap: http://testserver/sitemap.xml", self.client.get("/robots.txt").content.decode())
        chitara = instrument("Stratocaster")
        instrument("Jaguar", stoc=0)
        pagina = self.client.get(chitara.brand.get_absolute_url())
        self.assertContains(pagina, "<h1>Fender</h1>", html=True)
        self.assertEqual([i.name for i in pagina.context["instrumente"]], ["Stratocaster", "Jaguar"])  # unavailable last
        self.assertEqual(self.client.get("/branduri/9999").status_code, 404)


# ---------- task 4: every() with the last and second-to-last day of the month ----------

class ProgramareTest(TestCase):
    def setUp(self):
        self.planificator = programare.Planificator()

    def test_ultima_si_penultima_zi(self):
        job = self.planificator.every().ultima_zi_din_luna.at("23:30").do(lambda: None)
        self.assertEqual(job.data_in(2026, 2), datetime.datetime(2026, 2, 28, 23, 30))
        self.assertEqual(job.data_in(2028, 2), datetime.datetime(2028, 2, 29, 23, 30))  # leap year
        self.assertEqual(job.data_in(2026, 4), datetime.datetime(2026, 4, 30, 23, 30))
        job2 = self.planificator.every().penultima_zi_din_luna.at("08:00").do(lambda: None)
        self.assertEqual(job2.data_in(2026, 12), datetime.datetime(2026, 12, 30, 8, 0))
        self.assertEqual(job2.data_in(2028, 2), datetime.datetime(2028, 2, 28, 8, 0))

    def test_urmatoarea_rulare(self):
        job = self.planificator.every().ultima_zi_din_luna.at("23:30").do(lambda: None)
        self.assertGreater(job.next_run, datetime.datetime.now())
        self.assertEqual(job.next_run.day, job.data_in(job.next_run.year, job.next_run.month).day)
        # after a run, the next one is K months after the run's month: every 3 months
        job3 = self.planificator.every(3).penultima_zi_din_luna.at("08:00").do(lambda: None)
        job3.last_run = datetime.datetime(2027, 11, 29, 8, 0)
        job3._schedule_next_run()
        self.assertEqual(job3.next_run, datetime.datetime(2028, 2, 28, 8, 0))
        # a server off on that day: the next one that's still ahead
        job.last_run = datetime.datetime(2020, 1, 31, 23, 30)
        job._schedule_next_run()
        self.assertGreater(job.next_run, datetime.datetime.now())

    def test_ora_gresita_si_unitatile_obisnuite(self):
        with self.assertRaises(Exception):
            self.planificator.every().ultima_zi_din_luna.at("9 seara")
        # schedule's own units still work through our Job
        job = self.planificator.every(2).minutes.do(lambda: None)
        self.assertEqual(job.unit, "minutes")
        self.assertIn("Every 2 minutes", repr(job))

    def test_toate_taskurile_planificate(self):
        planificator = programare.planifica()
        nume = {job.job_func.__name__: job for job in planificator.get_jobs()}
        self.assertEqual(set(nume), {"sterge_neconfirmati", "trimite_newsletter", "alerta_stoc", "curatenie",
                                     "arhiveaza_accesari", "marcheaza_date_lipsa"})
        self.assertEqual(nume["sterge_neconfirmati"].interval, 2)  # K, from settings
        self.assertEqual(nume["trimite_newsletter"].start_day, "tuesday")  # Z = "marti"
        self.assertEqual(nume["arhiveaza_accesari"].unit, programare.LUNI)
        self.assertEqual(nume["arhiveaza_accesari"].zi_din_luna, -1)
        planificator.clear()

    def test_o_eroare_nu_opreste_planificatorul(self):
        def strica():
            raise RuntimeError("boom")

        with self.assertLogs("instruments.programare", "ERROR"):
            self.assertIsNone(programare.sigur(strica)())


# ---------- task 3.1: the unconfirmed accounts ----------

class NeconfirmatiTest(TestCase):
    def cont(self, nume, confirmat, minute, **altele):
        u = User.objects.create_user(nume, f"{nume}@example.com", "parola-lunga-123", **altele)
        User.objects.filter(pk=u.pk).update(email_confirmat=confirmat, date_joined=timezone.now() - timedelta(minutes=minute))
        return u

    @override_settings(NECONFIRMATI_STERSI_DUPA_MINUTE=60)
    def test_sterge_doar_vechii_neconfirmati(self):
        self.cont("vechi", False, 61)
        self.cont("nou", False, 30)
        self.cont("confirmat", True, 500)
        self.cont("angajat", False, 500, is_staff=True)
        with self.assertLogs("instruments.taskuri", "WARNING") as jurnal:
            self.assertEqual(taskuri.sterge_neconfirmati(), 1)
        self.assertIn("Deleted the account vechi (vechi@example.com", jurnal.output[0])
        self.assertEqual(set(User.objects.values_list("username", flat=True)), {"nou", "confirmat", "angajat"})


# ---------- task 3.2: the newsletter ----------

@override_settings(NEWSLETTER_VECHIME_MINUTE=60)
class NewsletterTest(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana")
        User.objects.filter(pk=self.ana.pk).update(date_joined=timezone.now() - timedelta(hours=2), email_confirmat=True)
        nou = User.objects.create_user("nou", "nou@example.com", "parola-lunga-123")
        User.objects.filter(pk=nou.pk).update(email_confirmat=True)  # 0 minutes old: too new
        blocat = User.objects.create_user("blocat", "b@example.com", "parola-lunga-123")
        User.objects.filter(pk=blocat.pk).update(date_joined=timezone.now() - timedelta(days=9), email_confirmat=True, blocat=True)
        self.strat = instrument("Stratocaster", stoc=1)
        self.tele = instrument("Telecaster", stoc=4)
        self.jaz = instrument("Jazzmaster", stoc=0)

    def test_destinatari(self):
        self.assertEqual(list(taskuri.destinatari_newsletter()), [User.objects.get(username="ana")])
        self.assertEqual(taskuri.trimite_newsletter(), 1)
        self.assertEqual(mail.outbox[0].to, ["ana@example.com"])
        self.assertTrue(mail.outbox[0].subject.startswith("Resonance this week, no. "))

    def test_continutul_se_schimba(self):
        # the instrument of the week is drawn each time, only from those in stock
        alese = {taskuri.continut_newsletter(self.ana, noroc=random.Random(s))["al_saptamanii"]["nume"] for s in range(20)}
        self.assertEqual(alese, {"Stratocaster", "Telecaster"})
        continut = taskuri.continut_newsletter(self.ana, noroc=random.Random(1))
        self.assertEqual([i["nume"] for i in continut["ultimele"]], ["Stratocaster"])  # STOC_SCAZUT=2
        self.assertEqual(len(continut["noi"]), 2)  # added this week, in stock
        # picked for the account's favourite category
        Profile.objects.create(user=self.ana, favorite_category=self.strat.category)
        continut = taskuri.continut_newsletter(self.ana, noroc=random.Random(1))
        self.assertEqual(continut["categorie"], "Guitars")
        self.assertNotIn(continut["al_saptamanii"]["nume"], [i["nume"] for i in continut["alese"]])


# ---------- task 3.3, ours: low stock, and the clean-up ----------

class TaskurileNoastreTest(TestCase):
    def test_alerta_stoc(self):
        admin = User.objects.create_user("produse", "produse@example.com", "parola-lunga-123")
        admin.groups.add(Group.objects.get(name=PRODUSE))
        scazut = instrument("Stratocaster", stoc=1)
        nevandut = instrument("Telecaster", stoc=1)
        multe = instrument("Jazzmaster", stoc=9)
        comanda = Order.objects.create(email="c@example.com", by_courier=False)  # collected: no address needed
        for i in (scazut, multe):
            OrderItem.objects.create(order=comanda, instrument=i, quantity=1, unit_price=i.price)
        self.assertEqual(taskuri.alerta_stoc(), [scazut])  # sold just now, and low; not the others
        self.assertEqual(mail.outbox[0].to, ["produse@example.com"])
        self.assertIn("Stratocaster: 1 left", mail.outbox[0].body)
        self.assertNotIn(nevandut.name, mail.outbox[0].body)
        # an hour later, nothing new sold: nothing to say
        Order.objects.filter(pk=comanda.pk).update(placed_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(taskuri.alerta_stoc(), [])

    def test_curatenie(self):
        dosar = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, dosar)
        vechi = dosar / "ana" / "factura-1.pdf"
        nou = dosar / "ana" / "factura-2.pdf"
        gol = dosar / "maria" / "factura-3.pdf"
        for fisier in (vechi, nou, gol):
            fisier.parent.mkdir(exist_ok=True)
            fisier.write_bytes(b"%PDF")
        demult = (timezone.now() - timedelta(days=40)).timestamp()
        import os
        os.utime(vechi, (demult, demult))
        os.utime(gol, (demult, demult))
        Session.objects.create(session_key="x" * 32, session_data="", expire_date=timezone.now() - timedelta(days=1))
        Session.objects.create(session_key="y" * 32, session_data="", expire_date=timezone.now() + timedelta(days=1))
        with override_settings(FACTURI_DOSAR=dosar, FACTURI_PASTRATE_ZILE=30):
            self.assertEqual(taskuri.curatenie(), (2, 1))
        self.assertTrue(nou.exists())
        self.assertFalse(vechi.exists())
        self.assertFalse((dosar / "maria").exists())  # left empty: gone
        self.assertEqual(list(Session.objects.values_list("session_key", flat=True)), ["y" * 32])


# ---------- task 4: the visits in the database, and their archive ----------

class ArhivaTest(TestCase):
    def setUp(self):
        self.dosar = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dosar)

    def vizite(self, cate, zile):
        moment = timezone.now() - timedelta(days=zile)
        for _ in range(cate):
            # a different address each: repeated text would shrink to nothing in the zip
            Accesare.objects.create(url=f"http://testserver/produse?x={uuid.uuid4().hex}", parametri={"x": ["a"]}, data=moment)

    def test_vizitele_sunt_in_baza_de_date(self):
        with redirect_stdout(StringIO()):
            self.client.get("/despre?a=1")
        accesare = Accesare.objects.get()
        self.assertEqual((accesare.pagina(), accesare.lista_parametri()), ("/despre", [("a", "1")]))

    def test_arhiveaza_vechile_si_le_sterge(self):
        self.vizite(3, zile=40)
        self.vizite(2, zile=5)
        with override_settings(ARHIVA_DOSAR=self.dosar, ACCESARI_ARHIVATE_DUPA_ZILE=30):
            cate, arhiva = taskuri.arhiveaza_accesari()
            self.assertEqual((cate, arhiva.name), (3, "accesari-001.zip"))
            self.assertEqual(Accesare.objects.count(), 2)  # the recent ones stay
            with zipfile.ZipFile(arhiva) as z:
                (nume,) = z.namelist()
                self.assertRegex(nume, r"^accesari-\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.json$")
                date_ = json.loads(z.read(nume))
            self.assertEqual(len(date_), 3)
            self.assertEqual(date_[0]["model"], "instruments.accesare")  # Django's format: loaddata reads it
            # a second archiving adds to the same zip
            self.vizite(1, zile=40)
            self.assertEqual(taskuri.arhiveaza_accesari()[1].name, "accesari-001.zip")
            with zipfile.ZipFile(arhiva) as z:
                self.assertEqual(len(z.namelist()), 2)
            # nothing old left: nothing to do
            self.assertEqual(taskuri.arhiveaza_accesari(), (0, None))

    def test_peste_d_incepe_arhiva_urmatoare(self):
        self.vizite(80, zile=40)
        with override_settings(ARHIVA_DOSAR=self.dosar, ACCESARI_ARHIVATE_DUPA_ZILE=30, ARHIVA_MAX_KB=1):
            taskuri.arhiveaza_accesari()  # past 1 KB: accesari-002.zip is made, empty, and is the current one
            self.assertEqual(sorted(p.name for p in self.dosar.iterdir()), ["accesari-001.zip", "accesari-002.zip"])
            self.assertEqual(taskuri.arhiva_curenta().name, "accesari-002.zip")
            self.vizite(1, zile=40)
            self.assertEqual(taskuri.arhiveaza_accesari()[1].name, "accesari-002.zip")


# ---------- task 5: "Actualizează date" and the missing details ----------

@override_settings(STRIPE_SECRET_KEY="")
class DateLipsaTest(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Pop")
        self.client.force_login(self.ana)

    def campuri(self, **altele):
        return {"username": "ana", "first_name": "Ana", "last_name": "Pop", "email": "ana@example.com", "phone": "",
                "level": "", "favorite_category": "", "date_of_birth": "", "primeste_oferte": "on", **altele}

    def test_butonul_de_pe_profil(self):
        self.assertContains(self.client.get("/profil"), '<a class="buton" href="/profil/date"><i class="fa-solid fa-pen" aria-hidden="true"></i> Update your details</a>', html=True)
        self.client.cookies["django_language"] = "ro"  # the lab's name for it
        self.assertContains(self.client.get("/profil"), '<a class="buton" href="/profil/date"><i class="fa-solid fa-pen" aria-hidden="true"></i> Actualizează date</a>', html=True)

    def test_un_singur_mesaj_rosu_cu_lista(self):
        pagina = self.client.get("/profil/date")
        goale = [m for m in pagina.context["mesaje_sus"] if "date-lipsa" in m.tags]
        self.assertEqual(len(goale), 1)
        self.assertEqual(goale[0].level_tag, "error")  # red
        text = pagina.content.decode()
        lista = text[text.index("You left some details empty"):]
        lista = lista[lista.index("<ul>"):lista.index("</ul>")]
        for camp in ("Phone", "Date of birth", "Delivery address"):
            self.assertIn(f"<li>{camp}</li>", lista)
        self.assertGreaterEqual(lista.count("<li>"), 2)
        self.assertContains(pagina, 'class="mesaj-site mesaj-error"')
        # with everything filled in, no message
        Address.objects.create(user=self.ana, label="Home", full_name="Ana Pop", phone="0721 000 000",
                               street="Strada Lăpușneanu 12", city="Iași", county="Iași")
        self.assertEqual(taskuri.date_importante_lipsa(self.ana), ["phone number"])

    def test_nimic_schimbat(self):
        self.client.get("/profil/date")  # the page as it was: its form filled in from the database
        raspuns = self.client.post("/profil/date", self.campuri(), follow=True)
        self.assertContains(raspuns, "Nothing changed")
        raspuns = self.client.post("/profil/date", self.campuri(phone="0721 000 000"), follow=True)
        self.assertContains(raspuns, "Your details are saved.")
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.phone, "0721 000 000")

    @override_settings(DATE_LIPSA_LA_ZILE=3)
    def test_taskul_zilnic_si_mesajul_o_singura_data(self):
        # signed up 1 day ago: not yet (NZL = 3 days, counted from the sign-up)
        User.objects.filter(pk=self.ana.pk).update(date_joined=timezone.now() - timedelta(days=1))
        self.assertEqual(taskuri.marcheaza_date_lipsa(), 0)
        User.objects.filter(pk=self.ana.pk).update(date_joined=timezone.now() - timedelta(days=4))
        self.assertEqual(taskuri.marcheaza_date_lipsa(), 1)
        # the next day: 1 day since the last notice, so not again
        self.assertEqual(taskuri.marcheaza_date_lipsa(), 0)
        # any page, once: the message, then never on a refresh or the next page
        with redirect_stdout(StringIO()):
            prima = self.client.get("/despre")
            a_doua = self.client.get("/despre")
            a_treia = self.client.get("/faq")
        self.assertContains(prima, "Your account is still missing: phone number, delivery address.")
        self.assertNotContains(a_doua, "Your account is still missing")
        self.assertNotContains(a_treia, "Your account is still missing")
        # NZL days after the last notice: flagged again
        User.objects.filter(pk=self.ana.pk).update(date_lipsa_anuntate_la=timezone.now() - timedelta(days=3))
        self.assertEqual(taskuri.marcheaza_date_lipsa(), 1)
        # everything filled in: unflagged, and no message
        User.objects.filter(pk=self.ana.pk).update(phone="0721 000 000")
        Address.objects.create(user=self.ana, label="Home", full_name="Ana Pop", phone="0721 000 000",
                               street="Strada Lăpușneanu 12", city="Iași", county="Iași")
        taskuri.marcheaza_date_lipsa()
        self.ana.refresh_from_db()
        self.assertFalse(self.ana.date_lipsa_de_aratat)
