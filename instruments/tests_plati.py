"""Card payments with Stripe. Run with the others:  python manage.py test instruments

These tests never reach Stripe: plati._client() is replaced (patch) by a stand-in that answers
like Stripe's sandbox would. What they check is what this site asks of Stripe (the parameters),
and what it does with each answer: paid, not paid yet, refused, expired, Stripe not answering.
"""
import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, patch

import stripe
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from stripe.params import PaymentMethodListParams, PaymentMethodUpdateParams
from stripe.params.checkout import SessionCreateParams

from . import plati
from .models import Address, Brand, Category, Distributor, Instrument, Order

PAGINA_STRIPE = "https://checkout.stripe.com/c/pay/cs_test_1"


def plata(id_):
    """A PaymentIntent, as Stripe returns it with expand=["latest_charge"]."""
    taxare = NS(payment_method_details=NS(card=NS(brand="visa", last4="4242")),
                receipt_url=f"https://pay.stripe.com/receipts/{id_}")
    return NS(id=id_, status="succeeded", latest_charge=taxare)


def card_salvat(id_="pm_1", ultimele="4242", marcaj="always"):
    """A saved card. marcaj: Stripe's allow_redisplay, whether it may be offered again."""
    return NS(id=id_, card=NS(brand="visa", last4=ultimele, exp_month=4, exp_year=2030), allow_redisplay=marcaj)


def sesiune(stare="open", platita="unpaid", id_="cs_test_1"):
    return NS(id=id_, url=PAGINA_STRIPE, status=stare, payment_status=platita,
              payment_intent="pi_1" if platita == "paid" else None)


def stripe_fals():
    """Stripe's sandbox, as far as this site can tell: a paid session, a known customer, one saved card."""
    s = MagicMock(name="StripeClient")
    s.v1.customers.create.return_value = NS(id="cus_1")
    s.v1.checkout.sessions.create.return_value = sesiune()
    s.v1.checkout.sessions.retrieve.return_value = sesiune("complete", "paid")
    s.v1.payment_intents.retrieve.side_effect = lambda id_, **_: plata(id_)
    s.v1.payment_methods.list.return_value = NS(data=[card_salvat()])
    s.v1.payment_methods.retrieve.return_value = NS(id="pm_1", customer="cus_1")
    s.v1.refunds.create.return_value = NS(id="re_1", status="succeeded")
    return s


def chei(tip):
    """The parameters Stripe's library (and so the API version it's pinned to) knows."""
    return {cheie for clasa in tip.__mro__ for cheie in getattr(clasa, "__annotations__", {})}


@override_settings(STRIPE_SECRET_KEY="sk_test_fals", STRIPE_WEBHOOK_SECRET="whsec_fals")
class PlataTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.chitara = Instrument.objects.create(name="Stratocaster", description="Plays.", price=Decimal("4599.90"), stock=3,
                                                category=categorie, brand=brand, distributor=distribuitor)
        cls.ana = get_user_model().objects.create_user(
            "ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Pop", phone="0721 000 000",
        )
        cls.acasa = Address.objects.create(user=cls.ana, label="Home", full_name="Ana Pop", phone="0721 000 000",
                                           street="Strada Lăpușneanu 12", city="Iași", county="Iași", is_default=True)

    def setUp(self):
        self.stripe = stripe_fals()
        inlocuire = patch("instruments.plati._client", return_value=self.stripe)
        inlocuire.start()
        self.addCleanup(inlocuire.stop)

    # ---------- helpers ----------

    def in_cos(self):
        """The guitar in the browser's cart, sent with "Cumpără" (lab 10: the cart is in localStorage)."""
        return self.client.post("/cos/cumpara", json.dumps({"produse": {str(self.chitara.pk): {"cantitate": 1}}}),
                                content_type="application/json")

    def oaspete_cu_cardul(self, trimite=True):
        """A guest orders with a new card; returns the answer (towards Stripe's page) and the order.
        trimite=False: the cart was sent with "Cumpără" already."""
        if trimite:
            self.in_cos()
        raspuns = self.client.post("/cos/comanda", {
            "email": "maria@example.com", "livrare": "curier", "plata": "card", "nume": "Maria Ionescu",
            "telefon": "0722 111 222", "strada": "Strada Florilor 12", "oras": "Cluj-Napoca", "judet": "Cluj",
            "confirmat": "da",
        })
        return raspuns, Order.objects.order_by("pk").last()  # None if nothing was ordered

    def ana_cu_card_salvat(self):
        self.ana.stripe_customer = "cus_1"
        self.ana.save(update_fields=["stripe_customer"])
        self.client.force_login(self.ana)

    def stoc(self):
        self.chitara.refresh_from_db()
        return self.chitara.stock

    def parametri(self, metoda):
        return metoda.call_args.kwargs["params"]

    # ---------- paying, on Stripe's page ----------

    def test_oaspete_spre_pagina_stripe(self):
        raspuns, comanda = self.oaspete_cu_cardul()
        self.assertEqual((raspuns.status_code, raspuns["Location"]), (303, PAGINA_STRIPE))
        self.assertEqual((comanda.status, comanda.stripe_session, comanda.user), ("placed", "cs_test_1", None))
        self.assertEqual(self.stoc(), 2)  # held for this order while it's paid
        # placed only once it's paid: the cart keeps its instruments, and no email goes out
        self.assertEqual(self.client.session.get("cos"), {str(self.chitara.pk): 1})
        self.assertEqual(self.client.session.get("comanda_in_plata"), str(comanda.cod))
        self.assertEqual(mail.outbox, [])

        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertLessEqual(set(p), chei(SessionCreateParams))  # every parameter is one Stripe knows
        self.assertNotIn("payment_method_types", p)  # refused by the API since September 2026
        self.assertEqual((p["mode"], p["allowed_payment_method_types"], p["customer_email"]), ("payment", ["card"], "maria@example.com"))
        self.assertNotIn("customer", p)
        # on a page in English, in euro: 4,599.90 lei at 5.09 is €903.71
        self.assertEqual(p["line_items"], [{"quantity": 1, "price_data": {
            "currency": "eur", "unit_amount": 90371, "product_data": {"name": "Stratocaster"}}}])
        self.assertEqual((p["adaptive_pricing"], p["locale"]), ({"enabled": False}, "en"))  # no other currency on Stripe's page
        self.assertTrue(p["success_url"].endswith(f"/comanda/{comanda.cod}/platita"))
        self.assertTrue(p["cancel_url"].endswith("/cos/comanda"))  # Stripe's back link: checkout, to change something
        self.assertEqual(self.stripe.v1.checkout.sessions.create.call_args.kwargs["options"],
                         {"idempotency_key": f"resonance-comanda-{comanda.numar}-oaspete"})

    def test_in_romana_se_plateste_in_lei(self):
        self.client.cookies["django_language"] = "ro"
        _, comanda = self.oaspete_cu_cardul()
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertEqual((p["line_items"][0]["price_data"]["currency"], p["line_items"][0]["price_data"]["unit_amount"], p["locale"]),
                         ("ron", 459990, "ro"))
        self.client.get(f"/comanda/{comanda.cod}/platita")
        self.assertIn("Ai plătit 4.599,90 lei cu cardul (Visa •••• 4242).", mail.outbox[0].body)

    def test_contul_isi_poate_salva_cardul(self):
        self.client.force_login(self.ana)
        self.in_cos()
        self.client.post("/cos/comanda", {"livrare": "curier", "adresa": self.acasa.pk, "plata": "card", "confirmat": "da"})
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertEqual(p["customer"], "cus_1")
        # a box to save the card, and an empty form: a new card was asked for, so no saved one is offered
        self.assertEqual(p["saved_payment_method_options"], {"payment_method_save": "enabled", "allow_redisplay_filters": ["unspecified"]})
        self.assertNotIn("customer_email", p)
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.stripe_customer, "cus_1")
        # the next order uses the same customer on Stripe
        self.in_cos()
        self.client.post("/cos/comanda", {"livrare": "curier", "adresa": self.acasa.pk, "plata": "card", "confirmat": "da"})
        self.assertEqual(self.stripe.v1.customers.create.call_count, 1)

    def test_stripe_nu_raspunde(self):
        self.stripe.v1.checkout.sessions.create.side_effect = stripe.APIConnectionError("no network")
        raspuns, _ = self.oaspete_cu_cardul()
        self.assertRedirects(raspuns, "/cos/comanda", fetch_redirect_response=False)
        self.assertFalse(Order.objects.exists())  # nothing ordered
        self.assertEqual(self.stoc(), 3)
        self.assertEqual(self.client.session.get("cos"), {str(self.chitara.pk): 1})  # the cart is still full
        self.assertContains(self.client.get("/cos/comanda"), "nothing was ordered")

    def test_intoarcerea_de_pe_stripe(self):
        _, comanda = self.oaspete_cu_cardul()
        raspuns = self.client.get(f"/comanda/{comanda.cod}/platita", follow=True)
        self.assertContains(raspuns, f"Paid. Thank you! Order {comanda.numar} is confirmed")
        self.assertEqual(raspuns.redirect_chain[-1][0], f"/comanda/{comanda.cod}")  # the order's own page
        self.assertFalse(self.client.session.get("cos"))  # paid: its instruments left the cart
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, comanda.stripe_payment, comanda.card), ("processing", "pi_1", "Visa •••• 4242"))
        self.assertEqual(comanda.receipt_url, "https://pay.stripe.com/receipts/pi_1")
        self.assertIsNotNone(comanda.paid_at)
        # the confirmation, then (lab 10) the invoice: an order paid by card gets it once it's paid
        self.assertEqual([m.subject for m in mail.outbox], [f"Order {comanda.numar} is confirmed", f"Your invoice for order {comanda.numar}"])
        self.assertIn("You paid €903.71 by card (Visa •••• 4242).", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["maria@example.com"])
        # coming back twice (a reload) confirms it once: one confirmation, one invoice (lab 10)
        self.client.get(f"/comanda/{comanda.cod}/platita")
        self.assertEqual(len(mail.outbox), 2)

    def test_intoarcere_fara_plata(self):
        """Arriving at the address proves nothing: Stripe says it isn't paid, so it isn't."""
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.retrieve.return_value = sesiune("open", "unpaid")
        raspuns = self.client.get(f"/comanda/{comanda.cod}/platita", follow=True)
        self.assertContains(raspuns, "Stripe hasn&#x27;t confirmed the payment yet")
        self.assertContains(raspuns, "Pay €903.71 by card")
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, comanda.paid_at), ("placed", None))
        self.assertEqual(mail.outbox, [])

    def test_pagina_de_plata_expirata(self):
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.retrieve.return_value = sesiune("expired", "unpaid")
        raspuns = self.client.get(f"/comanda/{comanda.cod}/platita", follow=True)
        self.assertEqual(raspuns.redirect_chain[-1][0], "/cos/comanda")  # back to checkout, the cart as it was
        self.assertContains(raspuns, "nothing was ordered and nothing was charged")
        self.assertFalse(Order.objects.filter(pk=comanda.pk).exists())  # never placed
        self.assertEqual((self.stoc(), self.client.session.get("cos")), (3, {str(self.chitara.pk): 1}))

    def test_plateste_din_nou(self):
        """"Pay now" on an order still waiting goes back to the same Stripe page."""
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.retrieve.return_value = sesiune("open", "unpaid")
        raspuns = self.client.post(f"/comanda/{comanda.cod}/plateste")
        self.assertEqual((raspuns.status_code, raspuns["Location"]), (303, PAGINA_STRIPE))

    def test_inapoi_de_pe_stripe_fara_plata(self):
        """Stripe's back link (or the browser's Back): nothing was ordered, everything can change."""
        _, comanda = self.oaspete_cu_cardul()
        pagina = self.client.get("/cos/comanda")
        self.stripe.v1.checkout.sessions.expire.assert_called_once_with("cs_test_1")  # nobody can pay it now
        self.assertFalse(Order.objects.filter(pk=comanda.pk).exists())  # the hold is let go
        self.assertEqual((self.stoc(), self.client.session.get("cos")), (3, {str(self.chitara.pk): 1}))
        self.assertIsNone(self.client.session.get("comanda_in_plata"))
        # the same choices as before, ready to change
        self.assertContains(pagina, 'value="Strada Florilor 12"')
        self.assertContains(pagina, 'value="maria@example.com"')
        self.assertContains(pagina, '<input type="radio" name="plata" value="card" id="id_plata_card" checked>', html=False)
        self.assertEqual(mail.outbox, [])

    def test_platita_intre_timp(self):
        """Back at checkout, but the payment went through in the meantime: the order's page."""
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.expire.side_effect = stripe.InvalidRequestError("Session is not open", None)
        raspuns = self.client.get("/cos/comanda")
        self.assertRedirects(raspuns, f"/comanda/{comanda.cod}", fetch_redirect_response=False)
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "processing")
        self.assertFalse(self.client.session.get("cos"))

    def test_ultima_privire_cu_cardul(self):
        self.in_cos()
        raspuns = self.client.post("/cos/comanda", {
            "email": "maria@example.com", "livrare": "curier", "plata": "card", "nume": "Maria Ionescu",
            "telefon": "0722 111 222", "strada": "Strada Florilor 12", "oras": "Cluj-Napoca", "judet": "Cluj",
        })
        self.assertContains(raspuns, "Pay €903.71</button>")
        self.assertContains(raspuns, "By card, on Stripe&#x27;s secure page, next")
        self.assertFalse(Order.objects.exists())
        self.stripe.v1.checkout.sessions.create.assert_not_called()

    # ---------- a saved card: Stripe's page too, with it filled in ----------

    def comanda_cu_cardul(self, plata_="card:pm_1", **altele):
        return self.client.post("/cos/comanda", {"livrare": "curier", "adresa": self.acasa.pk, "plata": plata_, "confirmat": "da", **altele})

    def test_cardul_salvat_se_plateste_pe_pagina_stripe(self):
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.list.return_value = NS(data=[card_salvat("pm_2", "4444"), card_salvat()])
        self.in_cos()
        pagina = self.client.get("/cos/comanda")
        self.assertContains(pagina, "Visa •••• 4242")
        self.assertContains(pagina, "Expires 04/30")
        self.assertContains(pagina, "Paid on Stripe's page, where it's already filled in.")
        self.assertContains(pagina, "A new card")
        self.assertContains(pagina, "4000 0025 0000 3155")  # the sandbox's test cards, shown with test keys
        self.assertContains(self.comanda_cu_cardul(confirmat=""), "Visa •••• 4242, on Stripe&#x27;s secure page, next")

        raspuns = self.comanda_cu_cardul()
        comanda = Order.objects.get()
        self.assertEqual((raspuns.status_code, raspuns["Location"]), (303, PAGINA_STRIPE))
        self.assertEqual((comanda.status, comanda.stripe_session), ("placed", "cs_test_1"))  # a hold, until it's paid there
        self.stripe.v1.payment_intents.create.assert_not_called()  # nothing is charged from here
        # the chosen card is the only one Stripe's page is asked to show, so it's the one filled in
        self.stripe.v1.payment_methods.update.assert_called_once_with("pm_1", params={"allow_redisplay": "limited"})
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertLessEqual(set(p), chei(SessionCreateParams))
        self.assertEqual((p["customer"], p["saved_payment_method_options"]),
                         ("cus_1", {"payment_method_save": "enabled", "allow_redisplay_filters": ["limited"]}))
        self.assertLessEqual({"allow_redisplay"}, chei(PaymentMethodUpdateParams))

        # paid there: the order is placed, in the account's orders
        self.assertRedirects(self.client.get(f"/comanda/{comanda.cod}/platita"), f"/profil/comenzi/{comanda.numar}", fetch_redirect_response=False)
        comanda.refresh_from_db()
        self.assertEqual((comanda.status, comanda.stripe_payment, comanda.card), ("processing", "pi_1", "Visa •••• 4242"))
        self.assertFalse(self.client.session.get("cos"))

    def test_alt_card_data_viitoare(self):
        """The card chosen last time goes back among the others, and both stay on the account."""
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.list.return_value = NS(data=[card_salvat("pm_2", "4444"), card_salvat(marcaj="limited")])
        self.assertEqual([c["id"] for c in plati.carduri(self.ana)], ["pm_2", "pm_1"])
        self.in_cos()
        self.comanda_cu_cardul("card:pm_2")
        self.assertEqual([(a.args[0], a.kwargs["params"]["allow_redisplay"]) for a in self.stripe.v1.payment_methods.update.call_args_list],
                         [("pm_2", "limited"), ("pm_1", "always")])

    def test_acelasi_card_data_viitoare(self):
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.list.return_value = NS(data=[card_salvat(marcaj="limited")])
        self.in_cos()
        self.assertEqual(self.comanda_cu_cardul().status_code, 303)
        self.stripe.v1.payment_methods.update.assert_not_called()  # it's marked already

    def test_cardul_nu_se_poate_marca(self):
        """Stripe didn't take the mark: its page shows every saved card, and the customer picks there."""
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.update.side_effect = stripe.APIConnectionError("no network")
        self.in_cos()
        with self.assertLogs("instruments.plati", "WARNING"):
            self.assertEqual(self.comanda_cu_cardul().status_code, 303)
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertEqual(p["saved_payment_method_options"]["allow_redisplay_filters"], ["always", "limited"])

    def test_cardul_altcuiva_nu_se_poate_alege(self):
        self.ana_cu_card_salvat()
        self.in_cos()
        self.assertContains(self.comanda_cu_cardul("card:pm_strain"), "Select a valid choice")
        self.stripe.v1.checkout.sessions.create.assert_not_called()

    # ---------- the cart: full until the order is placed ----------

    def test_cosul_se_goleste_doar_dupa_plata(self):
        """The order's page and the cart's get the mark that lets cos.js empty the browser's cart."""
        raspuns = self.in_cos()
        semn = raspuns.json()["semn"]
        _, comanda = self.oaspete_cu_cardul(trimite=False)
        self.stripe.v1.checkout.sessions.retrieve.return_value = sesiune("open", "unpaid")
        self.assertNotContains(self.client.get(f"/comanda/{comanda.cod}"), "data-cos-comandat")  # held, not paid
        self.stripe.v1.checkout.sessions.retrieve.return_value = sesiune("complete", "paid")
        pagina = self.client.get(f"/comanda/{comanda.cod}/platita", follow=True)
        self.assertContains(pagina, f'data-cos-comandat="{semn}"')
        self.assertContains(self.client.get("/cos_virtual"), f'data-cos-comandat="{semn}"')  # in case the first page never loaded

    def test_platita_fara_intoarcere(self):
        """Paid, and the page closed before coming back: the next time the cart opens, it's settled."""
        semn = self.in_cos().json()["semn"]
        _, comanda = self.oaspete_cu_cardul(trimite=False)
        self.stripe.v1.checkout.sessions.expire.side_effect = stripe.InvalidRequestError("Session is not open", None)
        pagina = self.client.get("/cos_virtual")
        self.assertContains(pagina, f"Order {comanda.numar} is paid. Thank you! Its instruments left your cart.")
        self.assertContains(pagina, f'data-cos-comandat="{semn}"')
        self.assertFalse(self.client.session.get("cos"))

    def test_cumpara_cu_o_plata_tocmai_incheiata(self):
        """"Buy" again, when the first payment went through: what's bought already isn't ordered twice."""
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.expire.side_effect = stripe.InvalidRequestError("Session is not open", None)
        self.assertEqual(self.in_cos().json(), {"ok": True, "redirect": "/cos_virtual"})
        self.assertFalse(self.client.session.get("cos"))
        self.assertContains(self.client.get("/cos_virtual"), f"Order {comanda.numar} is paid.")

    def test_plata_deschisa_si_stripe_nu_raspunde(self):
        """The payment can't be closed, so its instruments stay held, and the cart page counts them as in stock for this browser."""
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.expire.side_effect = stripe.APIConnectionError("no network")
        with self.assertLogs("instruments.views_cos", "WARNING"):
            self.assertContains(self.client.get("/cos_virtual"), "the payment you started is still open")
        adresa = f"/cos/date?id={self.chitara.pk}"
        self.assertEqual(self.client.get(adresa).json()["produse"][str(self.chitara.pk)]["stoc"], 3)
        self.assertEqual(self.client_class().get(adresa).json()["produse"][str(self.chitara.pk)]["stoc"], 2)  # for anyone else, 2
        with self.assertLogs("instruments.views_cos", "WARNING"):
            raspuns = self.in_cos()
        self.assertEqual((raspuns.status_code, raspuns.json()["ok"]), (503, False))
        self.assertEqual(Order.objects.get(), comanda)

    # ---------- cancelling one that isn't paid ----------

    def test_anulare_inainte_de_plata(self):
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.retrieve.return_value = sesiune("open", "unpaid")
        self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma")
        self.stripe.v1.checkout.sessions.expire.assert_called_once_with("cs_test_1")  # nobody can pay it now
        self.assertFalse(Order.objects.filter(pk=comanda.pk).exists())  # it was never placed
        self.assertEqual(self.stoc(), 3)

    def test_anulare_dar_tocmai_s_a_platit(self):
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.v1.checkout.sessions.expire.side_effect = stripe.InvalidRequestError("Session is not open", None)
        raspuns = self.client.post(f"/comanda/{comanda.cod}/anuleaza/confirma", follow=True)
        self.assertContains(raspuns, "paid in the meantime")
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "processing")

    # ---------- Stripe's webhook, and the check on a schedule ----------

    def test_webhook(self):
        _, comanda = self.oaspete_cu_cardul()
        self.stripe.construct_event.side_effect = stripe.SignatureVerificationError("bad", "t=1,v1=x")
        self.assertEqual(self.client.post("/plata/stripe", b"{}", content_type="application/json").status_code, 400)
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "placed")

        self.stripe.construct_event.side_effect = None
        self.stripe.construct_event.return_value = NS(type="checkout.session.completed", data=NS(object=NS(id="cs_test_1")))
        for _ in range(2):  # Stripe can send the same event twice
            raspuns = self.client.post("/plata/stripe", b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=1,v1=y")
            self.assertEqual(raspuns.status_code, 200)
        comanda.refresh_from_db()
        self.assertEqual(comanda.status, "processing")
        self.assertEqual(len(mail.outbox), 2)  # confirmed once, and its invoice (lab 10)

    @override_settings(STRIPE_WEBHOOK_SECRET="")
    def test_webhook_neconfigurat(self):
        self.assertEqual(self.client.post("/plata/stripe", b"{}", content_type="application/json").status_code, 400)

    def test_verifica_platile(self):
        _, platita = self.oaspete_cu_cardul()
        self.client = self.client_class()  # another customer: a browser has one payment open at a time
        _, expirata = self.oaspete_cu_cardul()
        Order.objects.filter(pk=expirata.pk).update(stripe_session="cs_test_2")
        self.stripe.v1.checkout.sessions.retrieve.side_effect = lambda id_: (
            sesiune("complete", "paid") if id_ == "cs_test_1" else sesiune("expired", "unpaid", id_)
        )
        iesire = StringIO()
        call_command("verifica_platile", stdout=iesire)
        self.assertIn("Paid since: 1. Not paid, let go: 1.", iesire.getvalue())
        self.assertEqual(Order.objects.get(pk=platita.pk).status, "processing")
        self.assertFalse(Order.objects.filter(pk=expirata.pk).exists())

    def test_comanda_fara_pagina_de_plata(self):
        """The server stopped before Stripe's page was made: nobody can pay it, so after a while it's let go."""
        _, comanda = self.oaspete_cu_cardul()
        Order.objects.filter(pk=comanda.pk).update(stripe_session="")
        comanda.refresh_from_db()
        self.assertIsNone(plati.sincronizeaza(comanda))  # its page may be in the making right now
        Order.objects.filter(pk=comanda.pk).update(placed_at=timezone.now() - timedelta(minutes=40))
        comanda.refresh_from_db()
        self.assertEqual(plati.sincronizeaza(comanda), "anulata")
        self.assertFalse(Order.objects.filter(pk=comanda.pk).exists())
        self.assertEqual(self.stoc(), 3)

    # ---------- the saved cards, on "Your details" ----------

    def test_cardurile_pe_pagina_detaliilor(self):
        self.ana_cu_card_salvat()
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, 'id="carduri"')
        self.assertContains(pagina, "Visa •••• 4242")
        self.assertContains(pagina, "04/30")
        p = self.parametri(self.stripe.v1.payment_methods.list)
        self.assertEqual(p, {"customer": "cus_1", "type": "card", "limit": 50})
        self.assertLessEqual(set(p), chei(PaymentMethodListParams))
        # one the customer didn't agree to keep isn't offered
        self.stripe.v1.payment_methods.list.return_value = NS(data=[card_salvat("pm_9", "0009", "unspecified")])
        self.assertEqual(plati.carduri(self.ana), [])

    def test_cardurile_cand_stripe_nu_raspunde(self):
        # the rest of the page still works; the cards' part says why it's empty
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.list.side_effect = stripe.APIConnectionError("no network")
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, "Stripe didn't answer, so your cards can't be shown right now.")
        self.assertContains(pagina, "Save my details")

    def test_adauga_card(self):
        self.ana_cu_card_salvat()
        self.stripe.v1.checkout.sessions.create.return_value = NS(id="cs_setup", url="https://checkout.stripe.com/c/pay/cs_setup")
        raspuns = self.client.post("/profil/carduri/nou")
        self.assertEqual((raspuns.status_code, raspuns["Location"]), (303, "https://checkout.stripe.com/c/pay/cs_setup"))
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertLessEqual(set(p), chei(SessionCreateParams))
        self.assertEqual((p["mode"], p["customer"], p["currency"]), ("setup", "cus_1", "eur"))  # nothing is charged
        self.assertTrue(p["success_url"].endswith("/profil/date?card=salvat"))
        self.assertTrue(p["cancel_url"].endswith("/profil/date?card=renuntat"))
        # back from Stripe: the message, at the cards, and the address without ?card=
        inapoi = self.client.get("/profil/date?card=salvat")
        self.assertRedirects(inapoi, "/profil/date#carduri", fetch_redirect_response=False)
        pagina = self.client.get("/profil/date")
        self.assertEqual([str(m) for m in pagina.context["mesaje_carduri"]], ["Your card is saved. It's offered first at checkout."])
        # at the top, only lab 9's list of the details left empty, if any
        self.assertEqual([m for m in pagina.context["mesaje_sus"] if "date-lipsa" not in m.tags], [])
        # changed their mind on Stripe's page: back at the cards, no message
        self.assertRedirects(self.client.get("/profil/date?card=renuntat"), "/profil/date#carduri", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/profil/date").context["mesaje_carduri"], [])

    def test_adauga_card_pastreaza_pagina_de_intors(self):
        # sent here by a pencil at checkout (?next=): Stripe brings the customer back with it kept
        self.ana_cu_card_salvat()
        self.stripe.v1.checkout.sessions.create.return_value = NS(id="cs_setup", url="https://checkout.stripe.com/c/pay/cs_setup")
        self.client.post("/profil/carduri/nou", {"next": "/cos/comanda"})
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertTrue(p["success_url"].endswith("/profil/date?card=salvat&next=%2Fcos%2Fcomanda"))
        self.assertRedirects(self.client.get("/profil/date?card=salvat&next=/cos/comanda"),
                             "/profil/date?next=%2Fcos%2Fcomanda#carduri", fetch_redirect_response=False)

    def test_cate_carduri_pe_pagina(self):
        # three on the page, every one in the window behind "See all"
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.list.return_value = NS(data=[
            card_salvat(f"pm_{i}", f"424{i}") for i in range(5)])
        pagina = self.client.get("/profil/date")
        self.assertEqual(len(pagina.context["carduri_pe_pagina"]), 3)
        self.assertContains(pagina, "See all 5 cards")
        text = pagina.content.decode()
        self.assertNotIn("Visa •••• 4244", text[:text.index('id="panou-carduri"')])
        self.assertIn("Visa •••• 4244", text[text.index('id="panou-carduri"'):])
        self.assertContains(pagina, '<button type="button" class="buton-secundar-link" commandfor="panou-carduri" command="show-modal" data-vedere="carduri-toate">')
        # back from removing one in the window: /profil/date itself, the window open, the message in it
        raspuns = self.client.post("/profil/carduri/sterge", {"card": "pm_1", "toate": "carduri"})
        self.assertRedirects(raspuns, "/profil/date", fetch_redirect_response=False)
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, 'closedby="any" data-panou open>')
        self.assertEqual([str(m) for m in pagina.context["mesaje_panou_carduri"]],
                         ["The card is removed. Stripe no longer keeps it for this account."])

    def test_adauga_card_fara_cheia_publica(self):
        # without STRIPE_PUBLISHABLE_KEY, "Add a card" is Stripe's page, even when asked for the form in the page
        self.ana_cu_card_salvat()
        pagina = self.client.get("/profil/date")
        self.assertEqual(pagina.context["card_in_pagina"], "")
        self.assertNotContains(pagina, 'data-vedere="card-nou"')
        self.assertNotContains(pagina, "carduri.js")
        self.stripe.v1.checkout.sessions.create.return_value = NS(id="cs_setup", url="https://checkout.stripe.com/c/pay/cs_setup")
        raspuns = self.client.post("/profil/carduri/nou", {"in_pagina": "1", "toate": "carduri"})
        self.assertEqual(raspuns.status_code, 303)
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertTrue(p["success_url"].endswith("/profil/date?card=salvat&toate=carduri"))  # back to the window
        # back from Stripe: /profil/date itself, with the cards' window open again
        self.assertRedirects(self.client.get("/profil/date?card=salvat&toate=carduri"), "/profil/date",
                             fetch_redirect_response=False)
        self.assertContains(self.client.get("/profil/date"), 'closedby="any" data-panou open>')

    @override_settings(STRIPE_PUBLISHABLE_KEY="pk_test_fals")
    def test_adauga_card_in_fereastra(self):
        # with the publishable key, Stripe's form shows in the cards' window
        self.ana_cu_card_salvat()
        pagina = self.client.get("/profil/date")
        self.assertContains(pagina, 'data-stripe="pk_test_fals" data-stripe-js="https://js.stripe.com/')
        self.assertContains(pagina, '<div class="panou-vedere" data-vedere="card-nou" hidden>')
        self.assertContains(pagina, 'data-panou="panou-carduri" data-vedere="card-nou"')  # the page's "Add a card"
        self.assertContains(pagina, "js/carduri.js")
        # carduri.js asks for the session: JSON, with what Stripe.js needs
        self.stripe.v1.checkout.sessions.create.return_value = NS(id="cs_setup", client_secret="cs_setup_secret_1")
        raspuns = self.client.post("/profil/carduri/nou", {"in_pagina": "1", "toate": "carduri"})
        self.assertEqual(raspuns.json(), {"clientSecret": "cs_setup_secret_1"})
        p = self.parametri(self.stripe.v1.checkout.sessions.create)
        self.assertLessEqual(set(p), chei(SessionCreateParams))
        self.assertEqual((p["mode"], p["ui_mode"], p["customer"]), ("setup", "embedded_page", "cus_1"))
        self.assertTrue(p["return_url"].endswith("/profil/date?card=salvat&toate=carduri"))
        self.assertNotIn("success_url", p)
        self.assertNotIn("cancel_url", p)
        # Stripe didn't answer: the window offers Stripe's own page instead
        self.stripe.v1.checkout.sessions.create.side_effect = stripe.APIConnectionError("no network")
        with self.assertLogs("instruments.views_portofel", "ERROR"):
            raspuns = self.client.post("/profil/carduri/nou", {"in_pagina": "1"})
        self.assertEqual(raspuns.status_code, 502)
        # without in_pagina (no JavaScript, or "Continue on Stripe's page"): Stripe's page, as before
        self.stripe.v1.checkout.sessions.create.side_effect = None
        self.stripe.v1.checkout.sessions.create.return_value = NS(id="cs_setup", url="https://checkout.stripe.com/c/pay/cs_setup")
        self.assertEqual(self.client.post("/profil/carduri/nou")["Location"], "https://checkout.stripe.com/c/pay/cs_setup")

    def test_sterge_card(self):
        self.ana_cu_card_salvat()
        raspuns = self.client.post("/profil/carduri/sterge", {"card": "pm_1"})
        self.assertRedirects(raspuns, "/profil/date#carduri", fetch_redirect_response=False)
        self.assertContains(self.client.get("/profil/date"), "The card is removed.")
        self.stripe.v1.payment_methods.detach.assert_called_once_with("pm_1")

    def test_nu_sterge_cardul_altcuiva(self):
        self.ana_cu_card_salvat()
        self.stripe.v1.payment_methods.retrieve.return_value = NS(id="pm_x", customer="cus_altcineva")
        raspuns = self.client.post("/profil/carduri/sterge", {"card": "pm_x"}, follow=True)
        self.assertContains(raspuns, "That card couldn&#x27;t be removed.")
        self.stripe.v1.payment_methods.detach.assert_not_called()

    def test_carduri_cer_cont(self):
        self.assertRedirects(self.client.get("/profil/date"), "/login?next=/profil/date", fetch_redirect_response=False)
        self.assertRedirects(self.client.post("/profil/carduri/nou"), "/login?next=/profil/carduri/nou", fetch_redirect_response=False)

    def test_clientul_nu_mai_exista_pe_stripe(self):
        """New keys in .env (another sandbox): the old customer id means nothing there; a new one is made."""
        self.ana.stripe_customer = "cus_vechi"
        self.ana.save(update_fields=["stripe_customer"])
        lista = self.stripe.v1.payment_methods.list
        lista.side_effect = [stripe.InvalidRequestError("No such customer: 'cus_vechi'", "customer", code="resource_missing"),
                             NS(data=[])]
        self.stripe.v1.customers.create.return_value = NS(id="cus_nou")
        self.assertEqual(plati.carduri(self.ana), [])
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.stripe_customer, "cus_nou")
        self.assertEqual(lista.call_args.kwargs["params"]["customer"], "cus_nou")
        cheie = self.stripe.v1.customers.create.call_args.kwargs["options"]["idempotency_key"]
        self.assertRegex(cheie, rf"^resonance-client-{self.ana.pk}-\d+$")  # not the first one's key

    # ---------- refunds, as asked of Stripe ----------

    def test_rambursarea_ceruta_la_stripe(self):
        _, comanda = self.oaspete_cu_cardul()
        self.client.get(f"/comanda/{comanda.cod}/platita")
        comanda.refresh_from_db()
        self.assertEqual(plati.ramburseaza(comanda).id, "re_1")
        creare = self.stripe.v1.refunds.create.call_args.kwargs
        self.assertEqual(creare["params"]["payment_intent"], "pi_1")
        self.assertEqual(creare["params"]["reason"], "requested_by_customer")
        self.assertEqual(creare["options"], {"idempotency_key": f"resonance-rambursare-{comanda.pk}"})
        self.stripe.v1.refunds.create.side_effect = stripe.InvalidRequestError(
            "Charge has already been refunded.", None, code="charge_already_refunded")
        self.assertIsNone(plati.ramburseaza(comanda))

    def test_rambursare_in_asteptare(self):
        """A refund the bank hasn't finished: the order's page asks Stripe again."""
        _, comanda = self.oaspete_cu_cardul()
        Order.objects.filter(pk=comanda.pk).update(status="refunded", refund_id="re_1", refund_status="pending",
                                                   refunded_at=timezone.now())
        self.stripe.v1.refunds.retrieve.return_value = NS(id="re_1", status="succeeded")
        self.client.get(f"/comanda/{comanda.cod}")
        comanda.refresh_from_db()
        self.assertEqual(comanda.refund_status, "succeeded")


class BaniTest(SimpleTestCase):
    def test_in_bani(self):
        self.assertEqual(plati.in_bani(Decimal("4599.90")), 459990)
        self.assertEqual(plati.in_bani(4599), 459900)
        self.assertEqual(plati.in_bani("0.005"), 1)  # half a ban rounds up, like a shop's till
        self.assertEqual(plati.in_bani(Decimal("903.71")), 90371)  # the same for euro, in cents

    def test_eticheta_card(self):
        self.assertEqual(plati.eticheta_card("mastercard", "4444"), "Mastercard •••• 4444")
        self.assertEqual(plati.eticheta_card("cartes_bancaires", "1001"), "Cartes Bancaires •••• 1001")
        self.assertEqual(plati.eticheta_card("unknown", "0000"), "Card •••• 0000")
