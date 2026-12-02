"""Lab 7, task 1: the welcome email, its confirmation link, and logging in only after it.

    python manage.py test instruments.tests_confirmare
"""
import re
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

User = get_user_model()
PAROLA = "acorduri-de-chitara-7"


@override_settings(STRIPE_SECRET_KEY="")
class ConfirmareTest(TestCase):
    def inregistreaza(self, client=None, **altele):
        date_ = {"username": "ana", "email": "ana@example.com", "password1": PAROLA, "password2": PAROLA,
                 "first_name": "Ana", "last_name": "Pop", "country": "Romania", "primeste_oferte": "on", **altele}
        with redirect_stdout(StringIO()):
            return (client or self.client).post("/inregistrare", date_)

    def logheaza(self, client=None, parola=PAROLA):
        with redirect_stdout(StringIO()):
            return (client or self.client).post("/login", {"username": "ana", "password": parola})

    def get(self, adresa, client=None):
        with redirect_stdout(StringIO()):
            return (client or self.client).get(adresa)

    def link(self, email=None):
        """The confirmation link from the text of the last email (or the given one)."""
        text = (email or mail.outbox[-1]).body
        return re.search(r"http://[^\s]+(/confirma_mail/[A-Za-z0-9]+)", text).group(1)

    # ---------- signing up ----------

    def test_contul_asteapta_confirmarea(self):
        raspuns = self.inregistreaza()
        self.assertRedirects(raspuns, "/inregistrare/trimis", fetch_redirect_response=False)
        ana = User.objects.get(username="ana")
        self.assertFalse(ana.email_confirmat)
        self.assertRegex(ana.cod, r"^[A-Za-z0-9]{32}$")  # random letters and digits
        self.assertLess(timezone.now() - ana.cod_generat_la, timedelta(minutes=1))
        self.assertNotIn("_auth_user_id", self.client.session)  # not logged in
        self.assertContains(self.get("/inregistrare/trimis"), "ana@example.com")

    def test_emailul_de_bun_venit(self):
        self.inregistreaza()
        ana = User.objects.get(username="ana")
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["ana@example.com"])
        self.assertIn("Welcome", email.subject)
        # the names, the username and the link, in both versions
        html = email.alternatives[0].content
        for text in (email.body, html):
            self.assertIn("Ana", text)
            self.assertIn("Pop", text)
            self.assertIn("ana", text)
            self.assertIn(f"/confirma_mail/{ana.cod}", text)
        # the logo: in the HTML as cid:, and inside the email as a picture next to it
        self.assertIn('src="cid:logo@resonance"', html)
        mesaj = email.message()
        poze = [parte for parte in mesaj.walk() if parte.get_content_type() == "image/png"]
        self.assertEqual(len(poze), 1)
        self.assertEqual(poze[0]["Content-ID"], "<logo@resonance>")
        self.assertTrue(any(parte.get_content_type() == "multipart/related" for parte in mesaj.walk()))

    def test_nu_se_poate_loga_inainte(self):
        self.inregistreaza()
        raspuns = self.logheaza()
        self.assertContains(raspuns, "Confirm your email address first")
        self.assertContains(raspuns, "a•••@example.com")  # where it went, half hidden
        self.assertContains(raspuns, "Send me the link again")  # the option to get it again
        self.assertNotIn("_auth_user_id", self.client.session)
        # a wrong password still says only that: it doesn't tell whether the account exists
        self.assertNotContains(self.logheaza(parola="gresita"), "Confirm your email")

    def test_retrimitere_din_pagina_de_login(self):
        self.inregistreaza()
        self.client = Client()  # another browser: only the login can ask for it again
        self.logheaza()
        mail.outbox.clear()
        raspuns = self.client.post("/confirma_mail/retrimite", follow=True)
        self.assertContains(raspuns, "We&#x27;ve sent the link again")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.link(), f"/confirma_mail/{User.objects.get(username='ana').cod}")  # still valid: the same

    def test_fara_cont_de_confirmat_nu_trimite(self):
        self.assertRedirects(self.client.post("/confirma_mail/retrimite"), "/login", fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)

    # ---------- the link ----------

    def test_linkul_confirma_si_logheaza_in_acelasi_browser(self):
        self.inregistreaza()
        raspuns = self.get(self.link())
        self.assertContains(raspuns, "Welcome to Resonance, Ana!")
        self.assertContains(raspuns, "What you can do now")
        self.assertContains(raspuns, 'href="/profil"')
        self.assertTrue(User.objects.get(username="ana").email_confirmat)
        self.assertIn("_auth_user_id", self.client.session)  # the browser that signed up: logged in
        self.assertContains(self.get("/profil"), "Hello, Ana")

    def test_linkul_din_alt_browser_doar_confirma(self):
        self.inregistreaza()
        altul = Client()
        raspuns = self.get(self.link(), altul)
        self.assertContains(raspuns, "Welcome to Resonance")
        self.assertContains(raspuns, "Your profile asks you to log in first.")
        self.assertNotIn("_auth_user_id", altul.session)
        self.assertRedirects(self.logheaza(altul), "/profil", fetch_redirect_response=False)  # and now it can

    def test_linkul_a_doua_oara(self):
        self.inregistreaza()
        link = self.link()
        self.get(link)
        self.assertContains(self.get(link), "Your email is already confirmed")
        self.assertContains(self.get(link + "/"), "already confirmed")  # the lab's format, with the last slash

    def test_linkul_expirat(self):
        self.inregistreaza()
        vechi = self.link()
        User.objects.filter(username="ana").update(cod_generat_la=timezone.now() - timedelta(hours=25))
        raspuns = self.get(vechi)
        self.assertContains(raspuns, "This link has run out")
        self.assertFalse(User.objects.get(username="ana").email_confirmat)
        # its button: a new code, by email; the old link stops working
        mail.outbox.clear()
        cod_vechi = vechi.rsplit("/", 1)[1]
        self.client.post("/confirma_mail/retrimite", {"cod": cod_vechi})
        nou = self.link()
        self.assertNotEqual(nou, vechi)
        self.assertContains(self.get(vechi), "This link doesn", status_code=404)
        self.assertContains(self.get(nou), "Welcome to Resonance")

    def test_linkul_expirat_si_la_login(self):
        self.inregistreaza()
        User.objects.filter(username="ana").update(cod_generat_la=timezone.now() - timedelta(hours=25))
        self.assertContains(self.logheaza(), "That link has run out")

    def test_cod_necunoscut(self):
        self.assertContains(self.get("/confirma_mail/mdj0iSSA1957a1pQ"), "This link doesn", status_code=404)

    # ---------- accounts that don't need it ----------

    def test_conturile_facute_din_cod_sunt_confirmate(self):
        # createsuperuser, the shell, the commands: only the sign-up form asks for the link
        self.assertTrue(User.objects.create_user("ion", "ion@example.com", "x").email_confirmat)
        self.assertTrue(User.objects.create_superuser("sef", "sef@example.com", "x").email_confirmat)

    def test_google_si_github_confirma_emailul(self):
        from .conturi_externe import gaseste_sau_creeaza

        nou, creat = gaseste_sau_creeaza("google_id", "123", "maria@example.com", "Maria", "Ionescu")
        self.assertTrue(creat and nou.email_confirmat)

    def test_parola_noua_prin_email_confirma_emailul(self):
        # the "Forgot your password?" link also proves the address is theirs
        self.inregistreaza()
        self.client.post("/parola-uitata", {"email": "ana@example.com"})
        link = re.search(r"http://[^\s]+(/parola-noua/\S+)", mail.outbox[-1].body).group(1)
        raspuns = self.client.get(link, follow=True)
        self.client.post(raspuns.redirect_chain[-1][0], {"new_password1": "alta-parola-lunga-9", "new_password2": "alta-parola-lunga-9"})
        self.assertTrue(User.objects.get(username="ana").email_confirmat)
        # and that email has the logo too, like every other
        self.assertIn('src="cid:logo@resonance"', mail.outbox[-1].alternatives[0].content)
