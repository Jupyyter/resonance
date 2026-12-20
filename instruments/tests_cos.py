"""The cart and checkout, for guests and accounts. Run with the others:  python manage.py test instruments

Lab 10: the cart is in the browser (localStorage, static/js/cos.js), where these tests can't go.
Here, self.local stands for it, and adauga() sends it to the server the way "Cumpără" does
(/cos/cumpara); from there on the order is made from the session's copy. The pages are in English,
so the orders are in euro (monede.py): the Stratocaster, 4599 lei, is €903.54.
"""
import json
import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings

from .cos import Cos, StocInsuficient, plaseaza_comanda
from .models import Address, Brand, Category, Distributor, Instrument, Order


# No Stripe here, whatever .env says: these tests never reach the internet. Card payments: tests_plati.py.
@override_settings(STRIPE_SECRET_KEY="", STRIPE_WEBHOOK_SECRET="")
class CosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")

        def instrument(nume, pret, stoc):
            return Instrument.objects.create(
                name=nume, description="Plays.", price=pret, stock=stoc,
                category=categorie, brand=brand, distributor=distribuitor,
            )

        cls.strat = instrument("Stratocaster", 4599, 3)
        cls.tele = instrument("Telecaster", 3999, 1)
        cls.epuizat = instrument("Jazzmaster", 5999, 0)
        cls.ana = get_user_model().objects.create_user(
            "ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Pop",
            phone="0721 000 000", country="Romania", county="Iasi", city="Iași", street="Strada Lăpușneanu 12",
        )
        cls.acasa = Address.objects.create(
            user=cls.ana, label="Home", full_name="Ana Pop", phone="0721 000 000",
            street="Strada Lăpușneanu 12", city="Iași", county="Iași", is_default=True,
        )

    def setUp(self):
        self.local = {}  # the browser's cart: {"<id>": quantity}

    def cumpara(self, produse):
        """"Cumpără": the browser's cart, as cos.js sends it."""
        corp = {"produse": {id: {"cantitate": cantitate, "pret": 1} for id, cantitate in produse.items()}}
        return self.client.post("/cos/cumpara", json.dumps(corp), content_type="application/json")

    def adauga(self, instrument, cantitate=1):
        """Adds to the browser's cart, then sends it with "Cumpără", ready for the checkout."""
        self.local[str(instrument.pk)] = self.local.get(str(instrument.pk), 0) + cantitate
        return self.cumpara(self.local)

    def in_cos(self):
        return self.client.session.get("cos", {})

    def comanda(self, **alegeri):
        """Checkout, past its last look at the order (confirmat=da: the window's button)."""
        return self.client.post("/cos/comanda", {"livrare": "curier", "plata": "cash_on_delivery", "confirmat": "da", **alegeri})

    # ---------- lab 10: the cart in the browser, "Cumpără" ----------

    def test_cumpara_trimite_cosul(self):
        raspuns = self.cumpara({str(self.strat.pk): 2, str(self.tele.pk): 1}).json()
        self.assertEqual((raspuns["ok"], raspuns["redirect"]), (True, "/cos/comanda"))
        self.assertEqual(self.in_cos(), {str(self.strat.pk): 2, str(self.tele.pk): 1})
        # the browser's price is never used: the order has the shop's
        self.comanda(**OASPETE)
        self.assertEqual(Order.objects.get().total(), 2 * Decimal("903.54") + Decimal("785.66"))

    def test_cumpara_nu_trece_de_stoc(self):
        self.cumpara({str(self.strat.pk): 7})
        self.assertEqual(self.in_cos(), {str(self.strat.pk): 3})
        self.assertContains(self.client.get("/cos/comanda"), "Stratocaster: only 3 left")

    def test_cumpara_epuizat_sau_inexistent(self):
        raspuns = self.cumpara({str(self.epuizat.pk): 1, "9999": 1})
        self.assertFalse(raspuns.json()["ok"])
        self.assertIn("None of these can be bought", raspuns.json()["mesaj"])
        self.assertEqual(self.in_cos(), {})

    def test_cumpara_doar_post_si_json(self):
        self.assertEqual(self.client.get("/cos/cumpara").status_code, 405)
        raspuns = self.client.post("/cos/cumpara", "nu e json", content_type="application/json")
        self.assertEqual(raspuns.status_code, 400)

    def test_cumpara_inlocuieste_cosul_trimis_inainte(self):
        self.cumpara({str(self.strat.pk): 2})
        self.cumpara({str(self.tele.pk): 1})
        self.assertEqual(self.in_cos(), {str(self.tele.pk): 1})

    def test_datele_produselor(self):
        date_ = self.client.get(f"/cos/date?id={self.strat.pk}&id={self.epuizat.pk}&id=9999&id=abc").json()["produse"]
        self.assertEqual(date_[str(self.strat.pk)], {
            "nume": "Stratocaster", "pret": "4599.00", "stoc": 3, "url": f"/produse/{self.strat.pk}",
            "imagine": "", "categorie": "Guitars",
        })
        self.assertEqual(date_[str(self.epuizat.pk)]["stoc"], 0)
        self.assertNotIn("9999", date_)

    def test_pagina_cosului(self):
        pagina = self.client.get("/cos_virtual")
        # drawn by cos.js from the browser's cart; the server sends the frame and "Cumpără"
        self.assertContains(pagina, "data-cos-pagina")
        self.assertContains(pagina, 'action="/cos/cumpara" data-cos-cumpara')
        self.assertContains(pagina, "Buy</button>")
        self.assertContains(pagina, '<option value="pret-a">Price, lowest first</option>', html=True)

    def test_cosul_ramane_pana_se_plaseaza_comanda(self):
        """"Cumpără" empties nothing. The mark it gets is on the first pages after the order is placed,
        and that's what tells cos.js to take the instruments out of the browser's cart."""
        semn = self.adauga(self.strat, 2).json()["semn"]
        for adresa in ("/cos/comanda", "/cos_virtual", "/cos/comanda"):  # the checkout, back to the cart, and again
            self.assertNotContains(self.client.get(adresa), "data-cos-comandat")
        self.assertEqual(self.in_cos(), {str(self.strat.pk): 2})

        raspuns = self.comanda(**OASPETE)
        self.assertEqual(self.in_cos(), {})
        self.assertContains(self.client.get(raspuns["Location"]), f'data-cos-comandat="{semn}"')
        self.assertContains(self.client.get("/cos_virtual"), f'data-cos-comandat="{semn}"')  # in case the first one never loaded
        self.assertNotContains(self.client_class().get(raspuns["Location"]), "data-cos-comandat")  # another browser's cart isn't touched
        # the next cart has its own mark, so this one's does nothing to it
        self.assertNotEqual(self.adauga(self.strat).json()["semn"], semn)

    def test_scripturile_stiu_unul_de_altul(self):
        """The two things the scripts and the server agree on by name: the mark of the cart ordered, and
        the list replaced by the filters, whose new cards need their controls drawn."""
        js = Path(settings.BASE_DIR) / "instruments/static/js"
        cos_js, filtre_js = (js / "cos.js").read_text(), (js / "filtre.js").read_text()
        self.assertIn('querySelector("[data-cos-comandat]")', cos_js)
        self.assertIn('document.dispatchEvent(new CustomEvent("vitrina-noua"))', filtre_js)
        self.assertIn('addEventListener("vitrina-noua"', cos_js)

    def test_stocul_scazut_intre_timp(self):
        self.adauga(self.strat, 3)
        self.adauga(self.tele, 1)
        Instrument.objects.filter(pk=self.strat.pk).update(stock=1)
        Instrument.objects.filter(pk=self.tele.pk).update(stock=0)
        # back to the cart page, which says what changed (cos.js, from /cos/date), before anything is ordered
        raspuns = self.client.get("/cos/comanda")
        self.assertRedirects(raspuns, "/cos_virtual", fetch_redirect_response=False)
        self.assertContains(self.client.get("/cos_virtual"), "Someone bought some of these while you were ordering.")
        self.assertEqual(self.in_cos(), {str(self.strat.pk): 1})

    def test_cosul_ramane_dupa_login(self):
        self.adauga(self.strat, 2)
        self.client.post("/login", {"username": "ana", "password": "parola-lunga-123"})
        self.assertEqual(self.in_cos(), {str(self.strat.pk): 2})

    def test_controalele_pe_paginile_produselor(self):
        # lab 10: the cart's controls are drawn by cos.js inside this box, from its data-*. Under the
        # cards too, on the site's lab version: tests_versiuni.py
        pagina = self.client.get(f"/produse/{self.strat.pk}")
        self.assertContains(pagina, f'data-id="{self.strat.pk}" data-nume="Stratocaster" data-pret="4599.00"')
        self.assertContains(pagina, 'data-stoc="3"')
        self.assertContains(pagina, "Stock: <strong>3</strong>")
        # unavailable: no controls, "Unavailable" in red, and a grey card on the listing
        pagina = self.client.get(f"/produse/{self.epuizat.pk}")
        self.assertNotContains(pagina, "data-cos-produs")
        self.assertContains(pagina, '<span class="indisponibil">Unavailable</span>')
        self.assertContains(self.client.get("/produse"), "card-indisponibil")

    def test_indisponibilele_la_final_in_orice_ordine(self):
        def ordinea(adresa):
            return [i.name for i in self.client.get(adresa).context["pagina"]]

        # newest first, by name, by price, either way: the Jazzmaster (stock 0) is always last
        for adresa in ("/produse", "/produse?by=name", "/produse?by=name&sort=d", "/produse?by=price&sort=d"):
            with self.subTest(adresa):
                self.assertEqual(ordinea(adresa)[-1], "Jazzmaster")
        self.assertEqual(ordinea("/produse?by=name"), ["Stratocaster", "Telecaster", "Jazzmaster"])
        self.assertEqual(ordinea("/produse?by=price&sort=d"), ["Stratocaster", "Telecaster", "Jazzmaster"])
        self.assertEqual(ordinea("/produse?by=price"), ["Telecaster", "Stratocaster", "Jazzmaster"])

    # ---------- checkout: a guest ----------

    def test_oaspete_cu_plata_la_livrare(self):
        self.adauga(self.strat, 2)
        self.adauga(self.tele, 1)
        pagina = self.client.get("/cos/comanda")
        self.assertContains(pagina, 'name="email"')  # a guest types it
        self.assertContains(pagina, "Have an account?")

        raspuns = self.comanda(**OASPETE)
        comanda = Order.objects.get()
        self.assertRedirects(raspuns, f"/comanda/{comanda.cod}", fetch_redirect_response=False)
        self.assertIsNone(comanda.user)
        self.assertEqual((comanda.email, comanda.full_name, comanda.status), ("maria@example.com", "Maria Ionescu", "processing"))
        self.assertIsNotNone(comanda.confirmed_at)  # cash on delivery: confirmed at once
        self.assertIn("Strada Florilor 12", comanda.delivery_address)
        self.assertEqual((comanda.delivery_city, comanda.delivery_county), ("Cluj-Napoca", "Cluj"))  # "cluj" spelled properly
        self.assertEqual((comanda.moneda, comanda.total()), ("eur", 2 * Decimal("903.54") + Decimal("785.66")))
        self.strat.refresh_from_db()
        self.tele.refresh_from_db()
        self.assertEqual((self.strat.stock, self.tele.stock), (1, 0))
        self.assertEqual(self.in_cos(), {})

        # the confirmation, in HTML and text, with the order's own link and the offer of an account;
        # then (lab 10) the invoice, with its PDF, kept in temporar-facturi/oaspeti for a guest
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[1].subject, f"Your invoice for order {comanda.numar}")
        email = mail.outbox[0]
        self.assertEqual((email.to, email.subject), (["maria@example.com"], f"Order {comanda.numar} is confirmed"))
        self.assertIn(f"/comanda/{comanda.cod}", email.body)
        self.assertIn("2 × Stratocaster", email.body)
        self.assertIn(f"/inregistrare?comanda={comanda.cod}", email.body)
        self.assertEqual(email.alternatives[0].mimetype, "text/html")

        pagina = self.client.get(raspuns["Location"]).content.decode()
        self.assertIn(f"Order {comanda.numar} is confirmed", pagina)
        self.assertIn("Order confirmed", pagina)  # the journey's first step
        self.assertIn("Create an account with that email", pagina)

    def test_oaspete_campuri_lipsa(self):
        self.adauga(self.strat)
        raspuns = self.comanda(email="maria@example.com", nume="Maria Ionescu", judet="Atlantis")
        self.assertContains(raspuns, "Fill this in.", count=3)  # phone, street, city
        self.assertContains(raspuns, "isn&#x27;t a Romanian county")
        self.assertContains(self.comanda(**{**OASPETE, "email": ""}), "This field is required.")
        self.assertFalse(Order.objects.exists())

    def test_ridicare_din_magazin(self):
        self.adauga(self.strat)
        # cash is paid to the courier, and without Stripe there's no card: nothing to pay with
        raspuns = self.comanda(**{**OASPETE, "livrare": "ridicare", "strada": ""})
        self.assertContains(raspuns, "Cash is paid to the courier")
        self.assertFalse(Order.objects.exists())

    @override_settings(DEBUG=True)
    def test_fara_stripe_spune_de_ce(self):
        self.adauga(self.strat)
        pagina = self.client.get("/cos/comanda")
        self.assertNotContains(pagina, 'value="card"')
        self.assertContains(pagina, "Card payments are off on this copy of the site")
        self.assertContains(self.comanda(**{**OASPETE, "plata": "card"}), "Select a valid choice")

    def test_linkul_comenzii(self):
        self.adauga(self.strat)
        self.comanda(**OASPETE)
        comanda = Order.objects.get()
        self.client.logout()  # another browser: the link alone opens it
        self.assertContains(self.client.get(f"/comanda/{comanda.cod}"), comanda.numar)
        self.assertEqual(self.client.get(f"/comanda/{uuid.uuid4()}").status_code, 404)
        self.assertEqual(self.client.get("/comanda/not-a-code").status_code, 404)

    # ---------- checkout: an account ----------

    def test_cont_cu_adresa_salvata(self):
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        pagina = self.client.get("/cos/comanda")
        self.assertNotContains(pagina, 'name="email"')  # the account's own
        self.assertContains(pagina, "Strada Lăpușneanu 12")
        self.assertContains(pagina, f'value="{self.acasa.pk}"')
        # managed on "Your details", which comes back here after
        self.assertContains(pagina, '<a class="alegeri-link" href="/profil/date?next=/cos/comanda#adrese">Manage your addresses</a>', html=True)

        raspuns = self.comanda(adresa=self.acasa.pk)
        comanda = Order.objects.get()
        self.assertRedirects(raspuns, f"/profil/comenzi/{comanda.numar}", fetch_redirect_response=False)
        self.assertEqual((comanda.user, comanda.email), (self.ana, "ana@example.com"))
        self.assertIn("Strada Lăpușneanu 12", comanda.delivery_address)
        self.assertEqual(comanda.delivery_county, "Iași")
        self.assertEqual(mail.outbox[0].to, ["ana@example.com"])
        self.assertNotIn("/inregistrare?comanda=", mail.outbox[0].body)  # has an account already

    def test_cont_adresa_noua_pastrata(self):
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        adresa = {k: v for k, v in OASPETE.items() if k != "email"}
        self.comanda(adresa="noua", salveaza="on", **adresa)
        self.assertEqual(Order.objects.get().delivery_city, "Cluj-Napoca")
        noua = self.ana.addresses.exclude(pk=self.acasa.pk).get()
        self.assertEqual((noua.street, noua.county, noua.is_default), ("Strada Florilor 12", "Cluj", False))

    def test_adresa_altcuiva(self):
        ion = get_user_model().objects.create_user("ion", "ion@example.com", "parola-lunga-123")
        a_lui_ion = Address.objects.create(user=ion, label="Home", full_name="Ion", phone="0722 000 000",
                                           street="Strada Mare 1", city="Arad", county="Arad")
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        self.assertContains(self.comanda(adresa=a_lui_ion.pk), "Select a valid choice")
        self.assertFalse(Order.objects.exists())

    def test_pretul_ramane_cel_de_atunci(self):
        self.adauga(self.strat)
        self.comanda(**OASPETE)
        Instrument.objects.filter(pk=self.strat.pk).update(price=9999)
        self.assertEqual(Order.objects.get().total(), Decimal("903.54"))

    def test_cos_gol(self):
        self.assertRedirects(self.client.get("/cos/comanda"), "/cos_virtual", fetch_redirect_response=False)
        self.assertContains(self.client.get("/cos_virtual"), "To check out, add an instrument to your cart and press Buy.")

    def test_stoc_vandut_in_timpul_comenzii(self):
        # two people with the last Telecaster in their carts: the second one's order fails
        self.adauga(self.tele)
        Instrument.objects.filter(pk=self.tele.pk).update(stock=0)  # the other buyer was faster
        self.comanda(**OASPETE)
        self.assertFalse(Order.objects.exists())
        self.tele.refresh_from_db()
        self.assertEqual(self.tele.stock, 0)  # never below 0

    def test_plaseaza_comanda_verifica_stocul_in_tranzactie(self):
        # the same, one level down: the stock check happens inside the locked transaction
        class Sesiune(dict):
            modified = False

        cos = Cos(type("Cerere", (), {"session": Sesiune(cos={str(self.tele.pk): 1})})())
        Instrument.objects.filter(pk=self.tele.pk).update(stock=0)
        with self.assertRaises(StocInsuficient):
            plaseaza_comanda(cos, email="a@example.com", nume="Ana", telefon="0721 000 000", curier=False, plata="card")
        self.assertFalse(Order.objects.exists())

    # ---------- the last look, before anything is placed ----------

    def test_ultima_privire_inainte_de_plasare(self):
        self.adauga(self.strat, 2)
        date_ = {"livrare": "curier", "plata": "cash_on_delivery", **OASPETE}
        raspuns = self.client.post("/cos/comanda", date_)  # the checkout's own button
        self.assertEqual(raspuns.status_code, 200)
        self.assertFalse(Order.objects.exists())  # nothing placed yet
        html = raspuns.content.decode()
        # one window with all of it, sent open: site.js makes it a real one (the page dims behind it)
        self.assertIn('<dialog class="dialog dialog-revizuire" id="revizuire" open data-modal', html)
        for text in ("2 × Stratocaster", "€1,807.08", "By courier, free",
                     "Maria Ionescu, Strada Florilor 12, Cluj-Napoca, Cluj, Romania", "0721 000 111",
                     "maria@example.com", "In cash, to the courier", 'name="confirmat" value="da"', "Place the order",
                     'commandfor="revizuire" command="close"'):
            with self.subTest(text=text):
                self.assertIn(text, html)
        # its button sends the same choices again, and that places it
        raspuns = self.client.post("/cos/comanda", {**date_, "confirmat": "da"})
        comanda = Order.objects.get()
        self.assertRedirects(raspuns, f"/comanda/{comanda.cod}", fetch_redirect_response=False)
        self.assertEqual(self.in_cos(), {})

    def test_adresa_din_detaliile_contului(self):
        """The address in "Your details" is offered at checkout, as "Your address"."""
        self.acasa.delete()  # no saved address
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        pagina = self.client.get("/cos/comanda")
        self.assertContains(pagina, '<input type="radio" name="adresa" value="cont" id="id_adresa_salvata" checked>', html=False)
        self.assertContains(pagina, "Your address")
        self.comanda(adresa="cont")
        comanda = Order.objects.get()
        self.assertEqual((comanda.full_name, comanda.delivery_city, comanda.delivery_county), ("Ana Pop", "Iași", "Iași"))
        self.assertIn("Strada Lăpușneanu 12", comanda.delivery_address)

    def test_adresa_contului_salvata_deja_nu_se_repeta(self):
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        self.assertNotContains(self.client.get("/cos/comanda"), 'value="cont"')  # it's "Home" already

    def test_numele_si_telefonul_contului(self):
        """Who receives or collects it: the account's name and phone, locked; changed on the account."""
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        pagina = self.client.get("/cos/comanda")
        self.assertContains(pagina, 'name="nume" value="Ana Pop" autocomplete="name" maxlength="150" disabled')
        self.assertContains(pagina, 'href="/profil/date?next=/cos/comanda#id_phone"')
        adresa = {k: v for k, v in OASPETE.items() if k != "email"}
        self.comanda(adresa="noua", **{**adresa, "nume": "Altcineva", "telefon": "0799 999 999"})
        comanda = Order.objects.get()
        self.assertEqual((comanda.full_name, comanda.phone), ("Ana Pop", "0721 000 000"))  # what came back was ignored

    # ---------- the account's orders, and guests' ----------

    def test_comenzile_mele_si_ale_altora(self):
        self.adauga(self.strat)
        self.client.force_login(self.ana)
        self.comanda(adresa=self.acasa.pk)
        comanda = Order.objects.get()
        lista = self.client.get("/profil/comenzi")
        self.assertContains(lista, comanda.numar)
        self.assertContains(lista, "Arrives ")
        # a card payment still on Stripe's page isn't an order yet: not listed
        Order.objects.filter(pk=comanda.pk).update(status="placed")
        self.assertNotContains(self.client.get("/profil/comenzi"), comanda.numar)
        Order.objects.filter(pk=comanda.pk).update(status="processing")
        alt_client = get_user_model().objects.create_user("ion", "ion@example.com", "parola-lunga-123")
        self.client.force_login(alt_client)
        self.assertEqual(self.client.get(f"/profil/comenzi/{comanda.numar}").status_code, 404)
        self.assertContains(self.client.get("/profil/comenzi"), "You haven't ordered anything yet.")

    def test_urmarire_trimite_linkul(self):
        self.adauga(self.strat)
        self.comanda(**OASPETE)
        comanda = Order.objects.get()
        mail.outbox.clear()
        # wrong email: the same page, and nothing sent
        self.assertContains(self.client.post("/urmarire", {"numar": comanda.numar, "email": "alt@example.com"}), "Check your email")
        self.assertEqual(len(mail.outbox), 0)
        self.client.post("/urmarire", {"numar": comanda.numar, "email": "MARIA@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(f"/comanda/{comanda.cod}", mail.outbox[0].body)

    def test_contul_nou_preia_comenzile_de_oaspete(self):
        self.adauga(self.strat)
        self.comanda(**OASPETE)
        comanda = Order.objects.get()
        # from the email's link: the form starts with the order's email
        self.assertContains(self.client.get(f"/inregistrare?comanda={comanda.cod}"), 'value="maria@example.com"')
        self.client.post("/inregistrare", {**CONT_NOU, "comanda": comanda.cod})
        maria = get_user_model().objects.get(username="maria")
        comanda.refresh_from_db()
        self.assertEqual(comanda.user, maria)
        self.assertEqual(maria.addresses.get().label, "Home")  # the sign-up address, saved for checkout

    def test_contul_nou_cu_alt_email_nu_preia_nimic(self):
        self.adauga(self.strat)
        self.comanda(**OASPETE)
        comanda = Order.objects.get()
        self.client.post("/inregistrare", {**CONT_NOU, "email": "altcineva@example.com", "comanda": comanda.cod})
        comanda.refresh_from_db()
        self.assertIsNone(comanda.user)


@override_settings(STRIPE_SECRET_KEY="", STRIPE_WEBHOOK_SECRET="")
class AdreseTest(TestCase):
    """The saved addresses, on "Your details": the list, each one's window, and their actions."""

    @classmethod
    def setUpTestData(cls):
        cls.ana = get_user_model().objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana")
        cls.acasa = Address.objects.create(
            user=cls.ana, label="Home", full_name="Ana Pop", phone="0721 000 000",
            street="Strada Lăpușneanu 12", city="Iași", county="Iași", is_default=True,
        )
        cls.birou = Address.objects.create(
            user=cls.ana, label="Work", full_name="Ana Pop", phone="0721 000 000",
            street="Bulevardul Carol I 11", city="Iași", county="Iași",
        )

    def setUp(self):
        self.client.force_login(self.ana)

    def noua(self, **altele):
        date = {"label": "Studio", "full_name": "Ana Pop", "phone": "0721 000 000",
                "street": "Strada Sărăriei 3", "city": "Iași", "county": "Iași", **altele}
        return {f"adresa-noua-{cheie}": valoare for cheie, valoare in date.items()}

    def test_pe_pagina_detaliilor(self):
        pagina = self.client.get("/profil/date")
        # one group of addresses, inside the account's form where its own address was; no address fields of its own
        self.assertContains(pagina, '<fieldset class="adrese-cont" id="adrese">')
        self.assertContains(pagina, "<legend>Your addresses</legend>", html=True)
        self.assertNotContains(pagina, "Saved addresses")
        self.assertNotContains(pagina, 'name="street"')
        self.assertContains(pagina, "Bulevardul Carol I 11")
        # each one's form waits in the addresses' window, filled in; Change is a button that opens the
        # window at it, like the Tags button on /produse (no link: the address in the browser stays)
        self.assertContains(pagina, f'<button type="button" class="buton-link" commandfor="panou-adrese" command="show-modal" data-vedere="adresa-{self.birou.pk}">')
        grup = pagina.content.decode().split('id="adrese"')[1].split("</fieldset>")[0]
        self.assertNotIn("<a ", grup)
        self.assertContains(pagina, '<dialog id="panou-adrese" class="dialog dialog-panou" aria-labelledby="adrese-toate-titlu" closedby="any" data-panou>')
        self.assertContains(pagina, f'<div class="panou-vedere" data-vedere="adresa-{self.birou.pk}" hidden>')
        self.assertContains(pagina, f'name="adresa-{self.birou.pk}-street" value="Bulevardul Carol I 11"')
        # a form can't sit inside another: the group's buttons name their small forms, drawn after the account's
        text = pagina.content.decode()
        sfarsit_formular = text.index("</form>", text.index('id="adrese"'))
        self.assertLess(text.index(f'form="adresa-{self.birou.pk}-sterge"'), sfarsit_formular)
        self.assertGreater(text.index(f'<form id="adresa-{self.birou.pk}-sterge"'), sfarsit_formular)
        self.assertGreater(text.index(f'<form id="adresa-{self.birou.pk}-implicita"'), sfarsit_formular)
        self.assertNotIn(f'id="adresa-{self.acasa.pk}-implicita"', text)  # the default one has no "Make it the default"
        # the account's form posts to its own page, wherever it's drawn
        self.assertContains(pagina, 'action="/profil/date"')
        # their old pages are gone, and so are their buttons on the profile and in the menu
        self.assertEqual(self.client.get("/profil/adrese").status_code, 404)
        self.assertEqual(self.client.get("/profil/carduri").status_code, 404)
        profil = self.client.get("/profil")
        self.assertNotContains(profil, "Your addresses")
        self.assertNotContains(profil, "Your cards")
        self.assertContains(profil, "Your details, addresses and cards")

    def test_cate_pe_pagina(self):
        # two fit on the page: no "See all" yet
        pagina = self.client.get("/profil/date")
        self.assertEqual(len(pagina.context["adrese_pe_pagina"]), 2)
        self.assertNotContains(pagina, "See all")
        # a third: the first two on the page (the default first), all three in the window
        Address.objects.create(user=self.ana, label="Studio", full_name="Ana Pop", phone="0721 000 000",
                               street="Strada Sărăriei 3", city="Iași", county="Iași")
        pagina = self.client.get("/profil/date")
        self.assertEqual([d["adresa"].label for d in pagina.context["adrese_pe_pagina"]], ["Home", "Studio"])
        self.assertContains(pagina, '<button type="button" class="buton-secundar-link" commandfor="panou-adrese" command="show-modal" data-vedere="adrese-toate">')
        self.assertContains(pagina, "See all 3 addresses")
        text = pagina.content.decode()
        grup, panou = text[text.index('id="adrese"'):text.index("</fieldset>", text.index('id="adrese"'))], text[text.index('id="panou-adrese"'):]
        self.assertNotIn("Bulevardul Carol I 11", grup)  # Work is only in the window
        self.assertIn("Bulevardul Carol I 11", panou[:panou.index("</dialog>")])

    def test_fereastra_ca_la_taguri(self):
        # the same <dialog> as the tags' on /produse: closed until a button opens it, closedby="any" always
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, '<dialog id="panou-adrese" class="dialog dialog-panou" aria-labelledby="adrese-toate-titlu" closedby="any" data-panou>')
        self.assertContains(pagina, '<div class="panou-vedere" data-vedere="adrese-toate" data-lista>')
        self.assertNotContains(pagina, "?toate=")
        # the window's own address, /profil/adrese/<id> or /noua, opened as a page: "Your details" with it open at that form
        self.assertRedirects(self.client.get(f"/profil/adrese/{self.birou.pk}"), f"/profil/date?adresa={self.birou.pk}",
                             fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/profil/adrese/noua"), "/profil/date?adresa=noua", fetch_redirect_response=False)
        pagina = self.client.get(f"/profil/date?adresa={self.birou.pk}")
        self.assertContains(pagina, f'aria-labelledby="adresa-{self.birou.pk}-titlu" closedby="any" data-panou open>')
        self.assertContains(pagina, f'<div class="panou-vedere" data-vedere="adresa-{self.birou.pk}">')
        self.assertContains(pagina, '<div class="panou-vedere" data-vedere="adresa-noua" hidden>')
        self.assertContains(pagina, 'data-vedere="adrese-toate" data-lista hidden>')

    def test_adresa_noua(self):
        raspuns = self.client.post("/profil/adrese/noua", self.noua())
        self.assertRedirects(raspuns, "/profil/date#adrese", fetch_redirect_response=False)
        self.assertTrue(self.ana.addresses.filter(label="Studio", is_default=False).exists())
        # its message shows under the addresses' title, not at the top of the page
        pagina = self.client.get("/profil/date")
        self.assertEqual([str(m) for m in pagina.context["mesaje_adrese"]], ["Saved: Studio."])
        # at the top, only lab 9's list of the details left empty, if any
        self.assertEqual([m for m in pagina.context["mesaje_sus"] if "date-lipsa" not in m.tags], [])

    def test_adresa_cu_greseli(self):
        # back to /profil/date (the address in the browser doesn't change), with the window open at the
        # form, what was typed, and the notes; nothing saved
        raspuns = self.client.post("/profil/adrese/noua", self.noua(street="", label=""))
        self.assertRedirects(raspuns, "/profil/date", fetch_redirect_response=False)
        self.assertFalse(self.ana.addresses.filter(full_name="Ana Pop", street="").exists())
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, 'aria-labelledby="adresa-noua-titlu" closedby="any" data-panou open>')
        self.assertContains(pagina, '<div class="panou-vedere" data-vedere="adresa-noua">')
        self.assertContains(pagina, 'aria-invalid="true"', count=2)
        self.assertContains(pagina, 'name="adresa-noua-city" value="Iași"')
        self.assertContains(pagina, 'action="/profil/date"')
        # shown once: reloading draws the page with the window closed
        self.assertNotContains(self.client.get("/profil/date"), "data-panou open>")

    def test_schimba(self):
        cheie = f"adresa-{self.birou.pk}"
        date = {f"{cheie}-label": "Office", f"{cheie}-full_name": "Ana Pop", f"{cheie}-phone": "0721 000 000",
                f"{cheie}-street": "Bulevardul Carol I 12", f"{cheie}-city": "Iași", f"{cheie}-county": "Iași",
                f"{cheie}-is_default": "on"}
        self.assertRedirects(self.client.post(f"/profil/adrese/{self.birou.pk}", date), "/profil/date#adrese",
                             fetch_redirect_response=False)
        self.birou.refresh_from_db()
        self.acasa.refresh_from_db()
        self.assertEqual((self.birou.label, self.birou.is_default, self.acasa.is_default), ("Office", True, False))

    def test_implicita_si_sterge(self):
        raspuns = self.client.post(f"/profil/adrese/{self.birou.pk}/implicita")
        self.assertRedirects(raspuns, "/profil/date#adrese", fetch_redirect_response=False)
        self.assertEqual(self.ana.addresses.get(is_default=True), self.birou)
        self.client.post(f"/profil/adrese/{self.birou.pk}/sterge")
        self.assertEqual(self.ana.addresses.get(is_default=True), self.acasa)  # the default passes on
        self.assertContains(self.client.get("/profil/date"), "Deleted: Work.")

    def test_din_fereastra(self):
        # sent from the window: back to /profil/date itself (no ?, no #), with the window open at the list
        # and the message in it, once
        raspuns = self.client.post("/profil/adrese/noua", {**self.noua(), "toate": "adrese"})
        self.assertRedirects(raspuns, "/profil/date", fetch_redirect_response=False)
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, 'aria-labelledby="adrese-toate-titlu" closedby="any" data-panou open>')
        self.assertEqual([str(m) for m in pagina.context["mesaje_panou_adrese"]], ["Saved: Studio."])
        self.assertEqual(pagina.context["mesaje_adrese"], [])
        self.assertNotContains(self.client.get("/profil/date"), "data-panou open>")
        # Make it the default and Delete, from the window's copy of the address
        self.assertContains(pagina, f'form="adresa-{self.birou.pk}-sterge" name="toate" value="adrese"')
        for adresa in (f"/profil/adrese/{self.birou.pk}/implicita", f"/profil/adrese/{self.birou.pk}/sterge"):
            self.assertRedirects(self.client.post(adresa, {"toate": "adrese"}), "/profil/date", fetch_redirect_response=False)
            self.assertContains(self.client.get("/profil/date"), 'closedby="any" data-panou open>')
        # with mistakes: the window at that form, with its arrow back to the list
        self.client.post("/profil/adrese/noua", {**self.noua(label=""), "toate": "adrese"})
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, "data-panou data-din-lista open>")
        self.assertContains(pagina, '<div class="panou-vedere" data-vedere="adresa-noua">')
        self.assertContains(pagina, 'name="toate" value="adrese" data-camp-lista>')

    def test_pagina_de_intors_ramane(self):
        # sent here from checkout (?next=): each action comes back with it, so Save or Cancel still goes there
        raspuns = self.client.post("/profil/adrese/noua", {**self.noua(), "next": "/cos/comanda"})
        self.assertRedirects(raspuns, "/profil/date?next=%2Fcos%2Fcomanda#adrese", fetch_redirect_response=False)
        pagina = self.client.get("/profil/date?next=/cos/comanda")
        self.assertContains(pagina, 'action="/profil/date"')
        # in the account's form and in every small form (each window, Make it the default, Delete)
        text = pagina.content.decode()
        # all but Log out and the footer's two forms (the language, the site's version), which come back to this page itself
        self.assertEqual(text.count('<input type="hidden" name="next" value="/cos/comanda">'), text.count('method="post"') - 3)
        # an address on another site isn't kept
        raspuns = self.client.post(f"/profil/adrese/{self.birou.pk}/implicita", {"next": "https://rau.example/"})
        self.assertRedirects(raspuns, "/profil/date#adrese", fetch_redirect_response=False)

    def test_adresa_altcuiva(self):
        alta = get_user_model().objects.create_user("ion", "ion@example.com", "parola-lunga-123")
        a = Address.objects.create(user=alta, label="Home", full_name="Ion", phone="0721 000 001",
                                   street="Strada 1", city="Iași", county="Iași")
        self.assertEqual(self.client.post(f"/profil/adrese/{a.pk}/sterge").status_code, 404)
        self.assertEqual(self.client.get(f"/profil/date?adresa={a.pk}").status_code, 200)  # no window for it
        self.assertEqual(self.client.get(f"/profil/date?adresa={a.pk}").context["panou_adrese"]["vedere"], "")


OASPETE = {
    "email": "maria@example.com", "nume": "Maria Ionescu", "telefon": "0721 000 111",
    "strada": "Strada Florilor 12", "oras": "Cluj-Napoca", "judet": "cluj",
}
CONT_NOU = {
    "username": "maria", "password1": "o-parola-lunga-123", "password2": "o-parola-lunga-123",
    "first_name": "Maria", "last_name": "Ionescu", "email": "maria@example.com", "phone": "0721 000 111",
    "country": "Romania", "county": "Cluj", "city": "Cluj-Napoca", "street": "Strada Florilor 12",
}
