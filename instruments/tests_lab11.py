"""Lab 11: the cache, the rating emails, SQL on /log, customer service, the instrument of the day, the
price in euro, the instruments looked at today, and Romanian. Run with the others:
python manage.py test instruments

The instrument of the day, the other currency on hover and the instruments looked at today are only on
the site's lab version, so their tests switch to it (pe_versiunea_de_laborator).
"""
import datetime
import gettext
import json
import re
import shutil
import tempfile
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

import schedule
from django.conf import settings
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.template import Context, Template
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone, translation

from . import cache_site, note, programare, relatii_clienti, taskuri, versiuni
from .grupuri import SITE
from .models import Accesare, Address, Brand, Category, Distributor, Instrument, Nota, Order, OrderItem, User, Vizualizare


def instrument(nume, pret=1000, stoc=5, categorie="Guitars"):
    cat, _ = Category.objects.get_or_create(name=categorie, defaults={"description": "Strings.", "icon": "guitar",
                                                                      "name_ro": "Chitări", "description_ro": "Corzi."})
    brand, _ = Brand.objects.get_or_create(name="Fender", defaults={"country": "USA"})
    distribuitor, _ = Distributor.objects.get_or_create(name="Test SRL", defaults={"email": "t@example.com"})
    return Instrument.objects.create(name=nume, description="Plays.", price=pret, stock=stoc, category=cat,
                                     brand=brand, distributor=distribuitor)


def liniste(functie, *args, **kwargs):
    """The visit log prints each visit (lab 1); the tests don't need to see it."""
    with redirect_stdout(StringIO()):
        return functie(*args, **kwargs)


def pe_versiunea_de_laborator(client):
    """What the footer's button does (versiuni.schimba)."""
    client.cookies[versiuni.COOKIE] = versiuni.LABORATOR


# ---------- task 1: the cache ----------

class CacheTest(TestCase):
    def setUp(self):
        self.chitara = instrument("Stratocaster")
        self.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana")

    def get(self, adresa, **altele):
        return liniste(self.client.get, adresa, **altele)

    def test_in_baza_de_date(self):
        self.assertEqual(settings.CACHES["default"]["BACKEND"], "django.core.cache.backends.db.DatabaseCache")
        cache.set("proba", 7)
        with connection.cursor() as c:
            c.execute(f"SELECT COUNT(*) FROM {settings.CACHES['default']['LOCATION']}")
            self.assertGreater(c.fetchone()[0], 0)

    def test_meniul_fara_interogarea_categoriilor(self):
        self.get("/despre")  # the fragment goes into the cache
        with CaptureQueriesContext(connection) as interogari:
            pagina = self.get("/despre")
        self.assertContains(pagina, "Guitars")
        self.assertFalse([q for q in interogari if '"instruments_category"' in q["sql"]], "the menu read the categories again")
        # a new category with an instrument: the fragment is deleted, and the menu has it at once
        instrument("Precision Bass", categorie="Basses")
        self.assertContains(self.get("/despre"), "Basses")

    def test_submeniul_staff_se_schimba_cu_grupul(self):
        self.client.force_login(self.ana)
        self.assertNotContains(self.get("/despre"), "Visit log")
        self.ana.groups.add(Group.objects.get(name=SITE))  # m2m_changed: her fragment is deleted
        self.assertContains(self.get("/despre"), "Visit log")

    def test_profilul_din_cache(self):
        self.client.force_login(self.ana)
        # a first page gives the browser its CSRF cookie; the copies are per cookies (Vary: Cookie)
        self.get("/despre")
        prima = self.get("/profil")
        self.assertIn("Cookie", prima["Vary"])
        self.assertFalse(prima.wsgi_request.din_cache)
        a_doua = self.get("/profil")
        self.assertTrue(a_doua.wsgi_request.din_cache)
        self.assertEqual(a_doua.content, prima.content)
        self.assertEqual(cache_site.settings.CACHE_PROFIL_SECUNDE, 5 * 24 * 3600)
        # another account: its own page, never Ana's
        ion = User.objects.create_user("ion", "ion@example.com", "parola-lunga-123", first_name="Ion")
        self.client.force_login(ion)
        self.get("/despre")
        self.assertContains(self.get("/profil"), "Hello, Ion")
        # Ana changes her name: her copies are deleted, the next page is made again
        self.client.force_login(self.ana)
        self.get("/despre")
        self.get("/profil")
        self.assertTrue(self.get("/profil").wsgi_request.din_cache)
        liniste(self.client.post, "/profil/date", {
            "username": "ana", "first_name": "Anca", "last_name": "", "email": "ana@example.com", "phone": "",
            "level": "", "favorite_category": "", "date_of_birth": "", "primeste_oferte": "on",
        })
        self.assertEqual(User.objects.get(pk=self.ana.pk).first_name, "Anca")
        self.assertEqual(cache.get(f"profil-chei.{self.ana.pk}"), None)  # her copies' list, deleted with them
        pagina = self.get("/profil")
        self.assertFalse(pagina.wsgi_request.din_cache)
        self.assertContains(pagina, "Hello, Anca")

    def test_o_adresa_noua_sterge_profilul(self):
        self.client.force_login(self.ana)
        self.get("/despre")
        self.get("/profil")
        self.assertTrue(self.get("/profil").wsgi_request.din_cache)
        Address.objects.create(user=self.ana, label="Home", full_name="Ana Pop", phone="0721 000 000",
                               street="Strada Lăpușneanu 12", city="Iași", county="Iași")
        self.assertFalse(self.get("/profil").wsgi_request.din_cache)

    def test_o_pagina_cu_mesaje_nu_intra_in_cache(self):
        self.client.force_login(self.ana)
        self.get("/despre")
        # lab 9's daily task flagged her: the next page has a message, so it's made without the cache
        User.objects.filter(pk=self.ana.pk).update(date_lipsa_de_aratat=True)
        prima = self.get("/profil")
        self.assertContains(prima, "Your account is still missing")
        self.assertFalse(prima.wsgi_request.din_cache)
        a_doua = self.get("/profil")
        self.assertNotContains(a_doua, "Your account is still missing")  # once, and not kept in the cache
        self.assertTrue(self.get("/profil").wsgi_request.din_cache)

    def test_produse_pe_pagina(self):
        for n in range(14):
            instrument(f"Chitara {n}")
        # chosen in the form: kept, also after the address is tidied
        liniste(self.client.get, "/produse?per_pagina=12", follow=True)
        pagina = self.get("/produse")
        self.assertEqual(pagina.context["per_pagina"], 12)
        self.assertEqual(len(pagina.context["pagina"]), 12)
        self.assertEqual(pagina.context["form"]["per_pagina"].value(), "12")
        # a category page too
        self.assertEqual(self.get("/categorii/Guitars").context["per_pagina"], 12)
        # back to 6 (the default, which the tidy address leaves out)
        liniste(self.client.get, "/produse?per_pagina=6&per_pagina_anterior=12", follow=True)
        self.assertEqual(self.get("/produse").context["per_pagina"], 6)
        # someone else (another session) has the default
        self.client.logout()
        self.client.cookies.clear()
        self.assertEqual(self.get("/produse").context["per_pagina"], settings.PROD_PER_PAG)

    def test_per_pagina_pentru_un_cont(self):
        self.client.force_login(self.ana)
        liniste(self.client.get, "/produse?per_pagina=18", follow=True)
        self.assertEqual(cache.get(f"per-pagina.cont.{self.ana.pk}"), 18)


# ---------- task 2: the rating emails ----------

@override_settings(STRIPE_SECRET_KEY="", CERERE_NOTA_DEMO_MINUTE=0, CERERE_NOTA_LA_LUNI=1)
class NoteTest(TestCase):
    def setUp(self):
        programare.planificator.clear()
        programare.preia_de_adaugat()  # anything left by an earlier test
        self.addCleanup(programare.planificator.clear)
        self.chitara = instrument("Stratocaster")
        self.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana")
        User.objects.filter(pk=self.ana.pk).update(email_confirmat=True)

    def cumpara(self, utilizator=None, confirmata=True):
        with self.captureOnCommitCallbacks(execute=True):
            comanda = Order.objects.create(user=utilizator or self.ana, email="ana@example.com", by_courier=False,
                                           payment_method=Order.Payment.CARD,
                                           status=Order.Status.PROCESSING,
                                           confirmed_at=timezone.now() if confirmata else None)
            OrderItem.objects.create(order=comanda, instrument=self.chitara, quantity=1, unit_price=self.chitara.price)
        programare.preia_de_adaugat()  # what the planner's loop does every second
        return comanda

    def joburi(self):
        return programare.planificator.get_jobs(note.eticheta(self.ana.pk, self.chitara.pk))

    def test_semnalul_programeaza_lunar(self):
        comanda = self.cumpara()
        joburi = self.joburi()
        self.assertEqual(len(joburi), 1)
        moment = timezone.localtime(comanda.confirmed_at).replace(tzinfo=None)
        urmatoarea = joburi[0].next_run
        self.assertEqual(urmatoarea.time(), moment.time().replace(microsecond=0))
        self.assertGreater(urmatoarea, moment + timedelta(days=27))
        self.assertLess(urmatoarea, moment + timedelta(days=32))
        self.assertIn("Every month on day", repr(joburi[0]))
        # bought again: still one task, so one email a month
        self.cumpara()
        self.assertEqual(len(self.joburi()), 1)

    def test_neconfirmata_sau_fara_cont_nu(self):
        self.cumpara(confirmata=False)
        self.assertEqual(self.joburi(), [])

    def test_lunar_de_la(self):
        job = programare.planificator.every().lunar_de_la(datetime.datetime(2099, 1, 31, 10, 30)).do(lambda: None)
        self.assertEqual(job.next_run, datetime.datetime(2099, 2, 28, 10, 30))
        job.last_run = job.next_run
        job._schedule_next_run()
        self.assertEqual(job.next_run, datetime.datetime(2099, 3, 31, 10, 30))
        trei = programare.planificator.every(3).lunar_de_la(datetime.datetime(2099, 11, 30, 8, 0)).do(lambda: None)
        self.assertEqual(trei.next_run, datetime.datetime(2100, 2, 28, 8, 0))  # 2100 isn't a leap year

    def test_emailul_cu_cinci_stele(self):
        self.cumpara()
        mail.outbox.clear()
        self.assertIs(taskuri.cere_nota(self.ana.pk, self.chitara.pk), True)
        self.assertEqual(len(mail.outbox), 1)
        html = mail.outbox[0].alternatives[0][0]
        cheie = note.cheie(self.ana.pk, self.chitara.pk)
        for n in range(1, 6):
            self.assertIn(f"/nota/{cheie}?nota={n}", html)
            self.assertIn(f">{n}</span>", html)  # the number, inside its star
        self.assertEqual(html.count("&#9733;"), 5)

    def test_dupa_nota_nici_email_nici_task(self):
        self.cumpara()
        Nota.objects.create(utilizator=self.ana, instrument=self.chitara, valoare=5)
        mail.outbox.clear()
        self.assertIs(taskuri.cere_nota(self.ana.pk, self.chitara.pk), schedule.CancelJob)
        self.assertEqual(mail.outbox, [])
        programare.planificator.clear()
        self.cumpara()  # bought again, rated already: no task
        self.assertEqual(self.joburi(), [])

    def test_anulata_opreste_taskul(self):
        comanda = self.cumpara()
        Order.objects.filter(pk=comanda.pk).update(status=Order.Status.CANCELLED)
        self.assertIs(taskuri.cere_nota(self.ana.pk, self.chitara.pk), schedule.CancelJob)

    def test_dupa_repornire(self):
        self.cumpara()
        programare.planificator.clear()
        note.programeaza_toate()
        self.assertEqual(len(self.joburi()), 1)

    def test_pagina_valideaza_parametrul(self):
        self.cumpara()
        adresa = f"/nota/{note.cheie(self.ana.pk, self.chitara.pk)}"
        for gresit in ("0", "6", "-1", "3.5", "trei", "", "٣"):
            pagina = liniste(self.client.get, adresa, {"nota": gresit})
            self.assertContains(pagina, "A rating is a whole number of stars", msg_prefix=gresit)
        pagina = liniste(self.client.get, adresa, {"nota": "4"})
        self.assertNotContains(pagina, "A rating is a whole number of stars")
        self.assertContains(pagina, 'id="nota-4" name="nota" value="4" checked', html=False)
        self.assertEqual(Nota.objects.count(), 0)  # opening the link saves nothing yet
        raspuns = liniste(self.client.post, adresa, {"nota": "4"}, follow=True)
        self.assertContains(raspuns, "Your rating is saved: 4 stars.")
        nota = Nota.objects.get()
        self.assertEqual((nota.utilizator, nota.instrument, nota.valoare), (self.ana, self.chitara, 4))
        # once only
        liniste(self.client.post, adresa, {"nota": "1"})
        self.assertEqual(Nota.objects.get().valoare, 4)
        self.assertContains(liniste(self.client.get, adresa, {"nota": "2"}), "You rated the Stratocaster")
        # the product page shows it
        self.assertContains(liniste(self.client.get, f"/produse/{self.chitara.pk}"), "from 1 buyer")

    def test_cheie_schimbata(self):
        self.cumpara()
        cheie = note.cheie(self.ana.pk, self.chitara.pk)
        schimbata = cheie.replace(f"{self.ana.pk}:", f"{self.ana.pk + 1}:", 1)
        self.assertEqual(liniste(self.client.get, f"/nota/{schimbata}?nota=5").status_code, 404)

    def test_programare_acum(self):
        self.cumpara()
        mail.outbox.clear()
        self.assertEqual(taskuri.cere_note_acum(), 1)
        self.assertEqual(len(mail.outbox), 1)


# ---------- task 3: the SQL on /log ----------

class LogSqlTest(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("site", "site@example.com", "parola-lunga-123")
        self.admin.groups.add(Group.objects.get(name=SITE))
        self.client.force_login(self.admin)
        self.client.cookies["django_language"] = "ro"  # the lab's own texts

    def test_fiecare_accesare_cu_comenzile_ei(self):
        liniste(self.client.get, "/despre")
        despre = Accesare.objects.filter(url__endswith="/despre").latest("id")
        self.assertTrue(despre.sql)
        self.assertTrue(all("sql" in c and "durata" in c for c in despre.sql))
        pagina = liniste(self.client.get, "/log", {"ultimele": "2", "sql": "true"})
        text = pagina.content.decode()
        self.assertEqual(text.count('class="jurnal-sql"'), 2)
        self.assertIn(f"Comenzi SQL: <strong>{len(despre.sql)}</strong>", text)
        self.assertIn("(această pagină, până acum)", text)
        self.assertIn("SELECT", text)
        self.assertIn("comenzi SQL, la toate accesările afișate", text)
        # without sql=true, none
        self.assertNotContains(liniste(self.client.get, "/log", {"ultimele": "2"}), 'class="jurnal-sql"')

    def test_parametru_gresit(self):
        self.assertContains(liniste(self.client.get, "/log", {"sql": "da"}), "sql poate fi true sau false")

    def test_totalul(self):
        liniste(self.client.get, "/despre")
        liniste(self.client.get, "/faq")
        doua = list(Accesare.objects.order_by("-id")[:2])
        pagina = liniste(self.client.get, "/log", {"iduri": ",".join(str(a.id) for a in doua), "sql": "true"})
        self.assertEqual(pagina.context["total_sql"], sum(len(a.sql) for a in doua))
        self.assertContains(pagina, f"Total: <strong>{sum(len(a.sql) for a in doua)}</strong>")

    def test_contextul_debug(self):
        self.assertIn("django.template.context_processors.debug", settings.TEMPLATES[0]["OPTIONS"]["context_processors"])
        self.assertIn("127.0.0.1", settings.INTERNAL_IPS)


# ---------- task 4: customer service ----------

class RelatiiClientiTest(TestCase):
    def la(self, zi, ora):
        """A moment in the week of 7 December 2026 (a Monday): zi 0 → Monday."""
        return timezone.make_aware(datetime.datetime(2026, 12, 7 + zi, *ora))

    def test_programul(self):
        luni = relatii_clienti.stare(self.la(0, (10, 0)))
        self.assertTrue(luni["deschis"])
        self.assertEqual(luni["pana_la"], "18:00")
        self.assertFalse(relatii_clienti.stare(self.la(1, (10, 0)))["deschis"])  # Tuesday: from 12:00
        self.assertEqual(relatii_clienti.stare(self.la(1, (19, 59)))["pana_la"], "20:00")
        self.assertFalse(relatii_clienti.stare(self.la(0, (18, 0)))["deschis"])  # the end is excluded
        self.assertFalse(relatii_clienti.stare(self.la(5, (12, 0)))["deschis"])  # Saturday: closed
        program = relatii_clienti.program()["zile"]
        self.assertGreaterEqual(len({p for p in program.values() if p}), 2)
        self.assertIn(None, program.values())

    def test_textele_din_laborator(self):
        with translation.override("ro"):
            self.assertEqual(relatii_clienti.stare(self.la(0, (9, 0)))["text"],
                             'Puteți contacta azi departamentul "Relații cu clienții" până la ora 18:00.')
            self.assertEqual(relatii_clienti.stare(self.la(6, (9, 0)))["text"],
                             'Serviciul "Relații cu Clienții" este indisponibil la această oră.')

    def test_din_fisier_si_in_subsol(self):
        dosar = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, dosar)
        fisier = dosar / "program.json"
        toate = {z: {"de_la": "00:00", "pana_la": "23:59"} for z in relatii_clienti.ZILE}
        fisier.write_text(json.dumps({"telefon": "+40 1", "program": toate}))
        with override_settings(PROGRAM_RELATII_CLIENTI=fisier):
            pagina = liniste(self.client.get, "/despre")
            self.assertContains(pagina, "department today until 23:59")
            fisier.write_text(json.dumps({"telefon": "+40 1", "program": {z: None for z in relatii_clienti.ZILE}}))
            import os
            os.utime(fisier, (1, 1))  # a different modification time: read again
            self.assertContains(liniste(self.client.get, "/despre"), "unavailable at this hour")


# ---------- task 5: the instrument of the day ----------

class ProdusulZileiTest(TestCase):
    def setUp(self):
        self.instrumente = [instrument(f"Chitara {n}") for n in range(5)]
        instrument("Epuizata", stoc=0)

    def test_acelasi_toata_ziua(self):
        primul = cache_site.produsul_zilei()
        self.assertGreater(primul.stock, 0)
        for _ in range(5):
            self.assertEqual(cache_site.produsul_zilei(), primul)
        cheie = f"produsul-zilei.{timezone.localdate().isoformat()}"
        self.assertEqual(cache.get(cheie), primul.pk)

    def test_expira_la_miezul_noptii(self):
        acum = timezone.make_aware(datetime.datetime(2026, 12, 2, 23, 0))
        self.assertEqual(cache_site.secunde_pana_la_miezul_noptii(acum), 3600)

    def test_in_trei_locuri(self):
        pe_versiunea_de_laborator(self.client)
        ales = cache_site.produsul_zilei()
        for adresa in ("/", "/produse", f"/produse/{[i for i in self.instrumente if i != ales][0].pk}"):
            self.assertContains(liniste(self.client.get, adresa), "Instrument of the day", msg_prefix=adresa)
        # not on its own page
        self.assertNotContains(liniste(self.client.get, f"/produse/{ales.pk}"), "Instrument of the day")


# ---------- task 6: the price, with the other currency on hover ----------

@override_settings(CURS_EUR=Decimal("5.09"))
class PretEuroTest(TestCase):
    def randeaza(self, limba, pret):
        with translation.override(limba):
            return Template('{% load magazin i18n %}{% pret_euro %}{% translate "Price" %}: {{ p|pret_local }} RON{% endpret_euro %}').render(Context({"p": pret}))

    def test_in_romana(self):
        text = self.randeaza("ro", Decimal("5090"))
        self.assertIn('Preț: 5.090,00 RON<span class="alta-moneda"> (1.000,00 EUR)</span>', text)

    def test_in_engleza(self):
        # the pages in English have their prices in euro (monede.py), so it's the lei that shows on hover
        self.assertIn('Price: €1,000<span class="alta-moneda"> (5,090.00 RON)</span>', self.randeaza("en", Decimal("5090")))

    def test_fara_pret_nu_schimba_nimic(self):
        text = Template("{% load magazin %}{% pret_euro %}No price here{% endpret_euro %}").render(Context())
        self.assertEqual(text, "No price here")

    def test_css_extern(self):
        css = (Path(settings.BASE_DIR) / "instruments/static/css/site.css").read_text()
        self.assertRegex(css, r"\.alta-moneda \{\s*display: none;")
        self.assertIn(".doua-monede:hover .alta-moneda", css)


# ---------- task 7: the instruments looked at today ----------

@override_settings(VIZ_PROD=3)
class VazuteAziTest(TestCase):
    def setUp(self):
        self.instrumente = [instrument(f"Chitara {n}") for n in range(6)]
        self.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123")
        pe_versiunea_de_laborator(self.client)

    def test_fara_cont_nimic(self):
        self.assertNotContains(liniste(self.client.get, "/produse"), "You looked at today")

    def test_doar_azi_ultimele_viz_prod(self):
        self.client.force_login(self.ana)
        acum = timezone.now()
        for n, i in enumerate(self.instrumente[:5]):
            Vizualizare.objects.create(utilizator=self.ana, instrument=i, data=acum - timedelta(minutes=10 - n))
        ieri = timezone.localtime().replace(hour=0, minute=0) - timedelta(hours=2)
        Vizualizare.objects.filter(instrument=self.instrumente[4]).update(data=ieri)  # yesterday: not shown
        pagina = liniste(self.client.get, "/cos_virtual").content.decode()
        sectiune = pagina[pagina.index("You looked at today"):]
        sectiune = sectiune[:sectiune.index("</section>")]
        self.assertEqual(sectiune.count("<li>"), 3)
        # newest first: 3, 2, 1
        self.assertLess(sectiune.index("Chitara 3"), sectiune.index("Chitara 2"))
        self.assertIn("Chitara 1", sectiune)
        self.assertNotIn("Chitara 0", sectiune)
        self.assertNotIn("Chitara 4", sectiune)

    def test_in_trei_locuri_fara_pagina_curenta(self):
        self.client.force_login(self.ana)
        liniste(self.client.get, f"/produse/{self.instrumente[0].pk}")
        for adresa in ("/produse", "/cos_virtual"):
            self.assertContains(liniste(self.client.get, adresa), "You looked at today", msg_prefix=adresa)
        # on its own page, the instrument isn't listed: with nothing else, the strip isn't there
        self.assertNotContains(liniste(self.client.get, f"/produse/{self.instrumente[0].pk}"), "You looked at today")
        self.assertContains(liniste(self.client.get, f"/produse/{self.instrumente[1].pk}"), "You looked at today")


# ---------- task 8: Romanian and English ----------

class LimbaTest(TestCase):
    def setUp(self):
        instrument("Stratocaster")
        # the local time is on the home page of the lab version (docs/versiuni.md)
        pe_versiunea_de_laborator(self.client)

    def test_engleza_implicit(self):
        pagina = liniste(self.client.get, "/")
        self.assertContains(pagina, '<html lang="en"')
        self.assertContains(pagina, "What we sell")
        self.assertContains(pagina, "Europe/London")
        self.assertContains(pagina, "Local time in London")
        self.assertContains(pagina, "Guitars")

    def test_ora_locala_doar_pe_versiunea_de_laborator(self):
        """The normal version's home page starts with the shop, not with the time and the project."""
        del self.client.cookies[versiuni.COOKIE]
        pagina = liniste(self.client.get, "/")
        for text in ("Europe/London", "Local time in", "About this project"):
            self.assertNotContains(pagina, text)
        self.assertContains(pagina, "What we sell")  # the rest is the same, and in the page's language

    def test_romana_din_cookie(self):
        raspuns = liniste(self.client.post, "/i18n/setlang/", {"language": "ro", "next": "/"})
        self.assertEqual(raspuns.cookies[settings.LANGUAGE_COOKIE_NAME].value, "ro")
        pagina = liniste(self.client.get, "/")
        self.assertContains(pagina, '<html lang="ro"')
        self.assertContains(pagina, "Ce vindem")
        self.assertContains(pagina, "Chitări")  # the category's Romanian name, from the model
        self.assertContains(pagina, "Corzi.")
        self.assertContains(pagina, "Europe/Bucharest")
        self.assertContains(pagina, "Ora locală în București")
        self.assertContains(pagina, ">Produse</a>")  # the menu

    def test_browserul_nu_alege_limba(self):
        self.assertContains(liniste(self.client.get, "/", HTTP_ACCEPT_LANGUAGE="ro"), "What we sell")

    def test_fisierul_po(self):
        dosar = Path(settings.BASE_DIR) / "locale/ro/LC_MESSAGES"
        # the compiled file (compilemessages), read the way Python's gettext reads it
        with open(dosar / "django.mo", "rb") as f:
            traduceri = gettext.GNUTranslations(f)
        self.assertGreaterEqual(len([k for k in traduceri._catalog if k]), 10)
        # every entry of the .po file has its translation (the header's msgstr aside)
        po = (dosar / "django.po").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'\nmsgstr ""\n\n', po), [])
