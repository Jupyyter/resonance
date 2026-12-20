"""The site's two versions (versiuni.py, docs/versiuni.md): the footer's button, what only the lab version
has, and "Buy" there, which places the order by itself. Run with the others:
python manage.py test instruments
"""
import json
import shutil
import tempfile
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import cache_site, livrare, note, versiuni
from .models import Brand, Category, Distributor, Instrument, Order, User, Vizualizare
from .tests_livrare import pasul


@override_settings(STRIPE_SECRET_KEY="", CURS_EUR=Decimal("5.09"))
class CuMagazin(TestCase):
    @classmethod
    def setUpTestData(cls):
        cache.clear()
        cls.categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        cls.brand = Brand.objects.create(name="Fender", country="USA")
        furnizor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.strat, cls.tele, cls.epuizata = (
            Instrument.objects.create(name=nume, description="Plays.", price=pret, stock=stoc, category=cls.categorie,
                                      brand=cls.brand, distributor=furnizor)
            for nume, pret, stoc in (("Stratocaster", 4599, 3), ("Telecaster", 3999, 2), ("Jazzmaster", 5999, 0))
        )
        cls.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Pop",
                                           phone="0721 000 000")

    def setUp(self):
        dosar = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, dosar)
        rama = override_settings(FACTURI_DOSAR=dosar)
        rama.enable()
        self.addCleanup(rama.disable)
        self.facturi = dosar

    def get(self, adresa, client=None, **altele):
        with redirect_stdout(StringIO()):  # the visit log prints each visit (lab 1)
            return (client or self.client).get(adresa, **altele)

    def post(self, adresa, date_=None, **altele):
        with redirect_stdout(StringIO()):
            return self.client.post(adresa, date_ or {}, **altele)

    def pe_laborator(self):
        self.client.cookies[versiuni.COOKIE] = versiuni.LABORATOR


class ButonulTest(CuMagazin):
    def test_normala_la_inceput_si_butonul(self):
        pagina = self.get("/despre")
        self.assertNotContains(pagina, "data-laborator")
        self.assertContains(pagina, 'action="/versiune"')
        self.assertContains(pagina, 'name="versiune" value="laborator"')
        self.assertContains(pagina, "Switch to the lab version")
        self.client.cookies["django_language"] = "ro"
        self.assertContains(self.get("/despre"), "Treci la versiunea de laborator")

    def test_dus_si_intors(self):
        raspuns = self.post("/versiune", {"versiune": "laborator", "next": "/produse?by=price"}, follow=True)
        self.assertEqual(raspuns.redirect_chain, [("/produse?by=price", 302)])  # the page it was pressed on
        self.assertGreater(self.client.cookies[versiuni.COOKIE]["max-age"], 300 * 24 * 3600)
        self.assertContains(raspuns, " data-laborator>")
        self.assertContains(raspuns, "You&#x27;re on the lab version of the site.")
        self.assertContains(raspuns, 'name="versiune" value="normala"')
        pagina = self.get("/despre")  # remembered, and said only once
        self.assertContains(pagina, "Switch to the normal version")
        self.assertNotContains(pagina, "on the lab version of the site.")

        raspuns = self.post("/versiune", {"versiune": "normala", "next": "/despre"}, follow=True)
        self.assertContains(raspuns, "back on the normal version of the site.")
        self.assertNotContains(raspuns, "data-laborator")
        self.assertEqual(self.client.cookies[versiuni.COOKIE].value, "")

    def test_ramane_dupa_login_si_logout(self):
        self.pe_laborator()
        self.post("/login", {"username": "ana", "password": "parola-lunga-123"})
        self.assertContains(self.get("/despre"), "data-laborator")
        self.post("/logout")
        self.assertContains(self.get("/despre"), "data-laborator")

    def test_doar_prin_post_si_doar_pe_site(self):
        self.assertEqual(self.get("/versiune").status_code, 405)
        for altundeva in ("https://rau.example/", "//rau.example/", "javascript:alert(1)", ""):
            with self.subTest(altundeva=altundeva):
                self.assertRedirects(self.post("/versiune", {"versiune": "laborator", "next": altundeva}), "/", fetch_redirect_response=False)

    def test_profilul_din_cache_are_versiunea_lui(self):
        """The profile page is kept whole in the cache (lab 11): one copy for each version."""
        self.client.force_login(self.ana)
        self.get("/despre")
        for laborator in (False, True, False):
            if laborator:
                self.pe_laborator()
            else:
                self.client.cookies.pop(versiuni.COOKIE, None)
            self.get("/profil")
            self.assertEqual(b" data-laborator>" in self.get("/profil").content, laborator)

    def test_scripturile_stiu_de_versiuni(self):
        """What the templates and the scripts agree on by name."""
        js = Path(settings.BASE_DIR) / "instruments/static/js"
        cos_js, filtre_js = (js / "cos.js").read_text(), (js / "filtre.js").read_text()
        self.assertIn('"laborator" in document.documentElement.dataset', cos_js)
        self.assertIn('"doarButon" in cutie.dataset', cos_js)
        self.assertIn('pe_loc: "peLoc" in formular.dataset', cos_js)
        # after filtering, both of the footer's forms come back to the address as it is now
        self.assertIn('querySelectorAll(".subsol [name=next]")', filtre_js)
        self.assertEqual(self.get("/produse?by=price").content.decode().count('name="next" value="/produse?by=price"'), 2)


class CeAreFiecareTest(CuMagazin):
    """Each thing's place on the two versions: what the labs ask for, and where, is on the lab one."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.ana)
        for instrument in (self.strat, self.tele):
            Vizualizare.objects.create(utilizator=self.ana, instrument=instrument)
        # the instrument of the day isn't shown on its own page
        self.alta = self.tele if cache_site.produsul_zilei() == self.strat else self.strat

    def unde_apare(self, text):
        locuri = {"acasa": "/", "lista": "/produse", "categorie": "/categorii/Guitars", "marca": f"/branduri/{self.brand.pk}",
                  "produs": f"/produse/{self.alta.pk}", "cos": "/cos_virtual", "comenzi": "/profil/comenzi"}
        return {nume for nume, adresa in locuri.items() if text in self.get(adresa).content.decode()}

    def test_versiunea_normala(self):
        for text in ("data-banner-oferta", "js/oferta.js", "Instrument of the day", "You looked at today", "alta-moneda", "data-pe-loc"):
            with self.subTest(text=text):
                self.assertEqual(self.unde_apare(text), set())
        # into the cart only from the instrument's own page, with one button (cos.js); on the cards, nothing
        self.assertEqual(self.unde_apare("data-cos-produs"), {"produs"})
        self.assertEqual(self.unde_apare("data-doar-buton"), {"produs"})

    def test_versiunea_de_laborator(self):
        self.pe_laborator()
        # lab 8: the offer, on one page; lab 10: the controls on the listings and the product page
        self.assertEqual(self.unde_apare("data-banner-oferta"), {"acasa"})
        self.assertEqual(self.unde_apare("data-cos-produs"), {"lista", "categorie", "marca", "produs"})
        self.assertEqual(self.unde_apare("data-doar-buton"), set())
        # lab 11: each tag in three templates, the fewest it asks for (the listing's is the categories' too)
        self.assertEqual(self.unde_apare("Instrument of the day"), {"acasa", "lista", "categorie", "produs"})
        self.assertEqual(self.unde_apare("You looked at today"), {"lista", "categorie", "produs", "cos"})
        self.assertEqual(self.unde_apare("data-pe-loc"), {"cos"})

    def test_oferta_din_laborator_nu_dispare_de_pe_pagina_ei(self):
        """The offer's own page depends on the permission the banner gave, not on the version."""
        self.pe_laborator()
        self.post("/oferta/primeste")
        self.client.cookies.pop(versiuni.COOKIE)
        self.assertEqual(self.get("/oferta").status_code, 200)


class CumparaPeLocTest(CuMagazin):
    """Lab 10, task 3: "Buy" sends the cart, the cart empties, the order is saved, the invoice is emailed."""

    def cumpara(self, produse, pe_loc=True, preturi=None):
        """"Buy", as cos.js sends it from the cart page of the lab version."""
        corp = {"pe_loc": pe_loc, "produse": {
            str(i.pk): {"cantitate": cate, "pret": float((preturi or {}).get(i, i.price))} for i, cate in produse.items()
        }}
        return self.post("/cos/cumpara", json.dumps(corp), content_type="application/json")

    def comanda(self, cont=None, limba="en", **altele):
        self.pe_laborator()
        self.client.cookies["django_language"] = limba
        if cont:
            self.client.force_login(cont)
        raspuns = self.cumpara(altele.get("produse") or {self.strat: 2, self.tele: 1})
        self.assertTrue(raspuns.json()["ok"], raspuns.json())
        return Order.objects.latest("pk"), raspuns.json()

    def test_cu_un_cont(self):
        with self.captureOnCommitCallbacks(execute=False):
            comanda, raspuns = self.comanda(self.ana)
        # all it knows is the account and what was bought
        self.assertEqual((comanda.user, comanda.email, comanda.full_name, comanda.phone), (self.ana, "ana@example.com", "Ana Pop", "0721 000 000"))
        self.assertEqual((comanda.payment_method, comanda.by_courier, comanda.delivery_address), ("unspecified", False, ""))
        self.assertTrue(comanda.fara_detalii)
        self.assertEqual((comanda.status, comanda.paid_at, comanda.moneda), ("processing", None, "eur"))
        self.assertIsNotNone(comanda.confirmed_at)
        self.assertEqual(comanda.total(), 2 * Decimal("903.54") + Decimal("785.66"))
        self.assertEqual([Instrument.objects.get(pk=i.pk).stock for i in (self.strat, self.tele)], [1, 1])
        # straight to its page, which tells cos.js to empty the browser's cart; the session's is empty already
        self.assertEqual(raspuns["redirect"], f"/profil/comenzi/{comanda.numar}")
        pagina = self.get(raspuns["redirect"])
        self.assertContains(pagina, f'data-cos-comandat="{raspuns["semn"]}"')
        self.assertContains(pagina, f"Order {comanda.numar} is placed. The invoice went to ana@example.com.")
        self.assertNotIn("cos", self.client.session)
        # one email, the invoice's, and its file in the account's folder
        self.assertEqual([(m.to, m.subject) for m in mail.outbox], [(["ana@example.com"], f"Your invoice for order {comanda.numar}")])
        self.assertEqual(mail.outbox[0].attachments[0][2], "application/pdf")
        self.assertEqual(len(list((self.facturi / "ana").glob("factura-*.pdf"))), 1)
        # lab 11: a purchase like any other, so the rating emails know about it
        self.assertIn((self.ana.pk, self.strat.pk), {(u, i) for u, i, _ in note.cumparari_fara_nota()})

    def test_fara_cont(self):
        comanda, raspuns = self.comanda()
        self.assertEqual((comanda.user, comanda.email, comanda.full_name), (None, "", ""))
        self.assertEqual(raspuns["redirect"], f"/comanda/{comanda.cod}")
        pagina = self.get(raspuns["redirect"])
        self.assertContains(pagina, "without an account and without an email address")
        self.assertNotContains(pagina, "The invoice went to")
        self.assertEqual(mail.outbox, [])  # nobody to send it to
        self.assertEqual(len(list((self.facturi / "oaspeti").glob("factura-*.pdf"))), 1)
        # so it's on the order's page
        self.assertContains(pagina, f'href="/comanda/{comanda.cod}/factura"')
        factura = self.get(f"/comanda/{comanda.cod}/factura")
        self.assertEqual((factura.status_code, factura["Content-Type"]), (200, "application/pdf"))
        self.assertTrue(factura.content.startswith(b"%PDF"))
        self.assertEqual(str(comanda), comanda.numar)

    def test_spune_doar_lucruri_generale(self):
        comanda, raspuns = self.comanda(self.ana)
        pagina = self.get(raspuns["redirect"])
        for text in ("it has no delivery address", "€2,592.74 in all, with no payment method chosen", "no route to follow", "Order received", "Being prepared"):
            self.assertContains(pagina, text)
        for text in ('class="traseu"', "Arrives", "Ready to collect", "Collected", "courier", "Updates go to", "cash"):
            self.assertNotContains(pagina, text)
        self.assertContains(pagina, '<h2 id="titlu-urmarire">Being prepared</h2>', html=True)  # no "Arrives ..."
        # days later: on its way, then delivered, without a place, an email, or a way to send it back
        livrare.avanseaza(comanda, pasul(comanda, "plecata"))
        self.assertEqual((comanda.status, set(comanda.events.values_list("place", flat=True))), ("shipped", {""}))
        livrare.avanseaza(comanda, pasul(comanda, "livrata"))
        self.assertEqual((comanda.status, comanda.paid_at, comanda.se_poate_returna), ("delivered", None, False))
        self.assertEqual(len(mail.outbox), 1)  # still only the invoice
        pagina = self.get(raspuns["redirect"])
        self.assertContains(pagina, "Delivered")
        self.assertNotContains(pagina, "Send it back")
        self.assertRedirects(self.get(f"/comanda/{comanda.cod}/retur"), raspuns["redirect"], fetch_redirect_response=False)
        lista = self.get("/profil/comenzi")
        self.assertContains(lista, comanda.numar)
        self.assertNotContains(lista, "Collected")

    def test_se_poate_anula(self):
        for cont in (None, self.ana):
            with self.subTest(cont=cont):
                mail.outbox.clear()
                comanda, raspuns = self.comanda(cont)
                trimise = len(mail.outbox)
                self.assertContains(self.get(f"/comanda/{comanda.cod}/anuleaza"), "Nothing has been charged")
                self.post(f"/comanda/{comanda.cod}/anuleaza/confirma")
                comanda.refresh_from_db()
                self.assertEqual((comanda.status, Instrument.objects.get(pk=self.strat.pk).stock), ("cancelled", 3))
                self.assertContains(self.get(raspuns["redirect"]), "Cancelled. Nothing was charged.")
                self.assertEqual(len(mail.outbox) - trimise, 1 if cont else 0)
                if cont:  # about the order, without the shop's address or a payment it never had
                    self.assertNotIn("Collect it from", mail.outbox[-1].body)

    def test_ceva_s_a_schimbat_intre_timp(self):
        """Nothing is ordered unless the cart is still the one the page showed."""
        self.pe_laborator()
        Instrument.objects.filter(pk=self.tele.pk).update(stock=1)
        for caz, cerute, preturi in (
            ("fewer left", {self.strat: 1, self.tele: 2}, None),
            ("another price", {self.strat: 1}, {self.strat: 4500}),
            ("sold out", {self.strat: 1, self.epuizata: 1}, None),
        ):
            with self.subTest(caz=caz):
                self.assertEqual(self.cumpara(cerute, preturi=preturi).json(), {"ok": True, "redirect": "/cos_virtual"})
                self.assertContains(self.get("/cos_virtual"), "Nothing was ordered: something in your cart changed meanwhile.")
        # an instrument that left the shop, and a cart without its prices
        for produse in ({"9999": {"cantitate": 1, "pret": 1}, str(self.strat.pk): {"cantitate": 1, "pret": 4599}}, {str(self.strat.pk): 1}):
            raspuns = self.post("/cos/cumpara", json.dumps({"pe_loc": True, "produse": produse}), content_type="application/json")
            self.assertEqual(raspuns.json()["redirect"], "/cos_virtual")
        self.assertFalse(self.cumpara({self.epuizata: 1}).json()["ok"])
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(Instrument.objects.get(pk=self.strat.pk).stock, 3)

    def test_doar_cand_pagina_a_spus_asa(self):
        """The page and the cookie have to agree: a cart page left open from the other version, where
        "Buy" meant something else, never places an order by itself."""
        self.assertEqual(self.cumpara({self.strat: 1}, pe_loc=True).json()["redirect"], "/cos/comanda")
        self.pe_laborator()
        self.assertEqual(self.cumpara({self.strat: 1}, pe_loc=False).json()["redirect"], "/cos/comanda")
        self.assertRedirects(self.get("/cos/comanda"), "/cos_virtual", fetch_redirect_response=False)  # no checkout on the lab version
        self.assertEqual(Order.objects.count(), 0)

    def test_pagina_cosului_spune_ce_face_butonul(self):
        self.assertContains(self.get("/cos_virtual"), "Next: where it goes and how you pay.")
        self.pe_laborator()
        pagina = self.get("/cos_virtual")
        self.assertContains(pagina, "Buy places the order right away")
        self.assertContains(pagina, "so there's no email to send the invoice to")
        self.assertNotContains(pagina, "Next: where it goes")
        self.client.force_login(self.ana)
        self.assertContains(self.get("/cos_virtual"), "The invoice goes to ana@example.com.")

    def test_factura_doar_pentru_o_comanda_confirmata(self):
        comanda = Order.objects.create(email="ana@example.com", by_courier=False)  # a card payment still open
        self.assertEqual(self.get(f"/comanda/{comanda.cod}/factura").status_code, 404)

    def test_emailul_lipseste_doar_aici(self):
        """The database's own rule: every order that went through the checkout has an email."""
        for plata in ("card", "cash_on_delivery", "bank_transfer"):
            with self.subTest(plata=plata), self.assertRaisesMessage(IntegrityError, "order_has_email"), transaction.atomic():
                Order.objects.create(email="", payment_method=plata, delivery_address="Ana\nStrada Lunii 12")

    def test_in_administrare(self):
        comanda, _ = self.comanda()
        sef = User.objects.create_superuser("sef", "sef@example.com", "parola-lunga-123")
        admin = Client()
        admin.force_login(sef)
        self.assertContains(self.get("/admin/instruments/order/?payment_method__exact=unspecified", admin), comanda.numar)
        pagina = self.get(f"/admin/instruments/order/{comanda.pk}/change/", admin)
        self.assertContains(pagina, '<option value="unspecified" selected>Not chosen</option>', html=True)
        self.assertLess(timezone.now() - comanda.confirmed_at, timedelta(minutes=1))
