"""'Forgot your password?': the email with the link, the new password, and the link's limits.
Run with the others:  python manage.py test instruments

Django's test runner keeps the emails in mail.outbox instead of sending them.
"""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse

User = get_user_model()
PAROLA_NOUA = {"new_password1": "o-parola-noua-lunga", "new_password2": "o-parola-noua-lunga"}


class ParolaUitataTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user("ana", "ana.pop@example.com", "parola-veche-123", first_name="Ana")

    def cere_link(self, email):
        return self.client.post(reverse("instruments:parola_uitata"), {"email": email})

    def link_din_email(self):
        """The address of the link in the last email, without the http://testserver part."""
        return re.search(r"https?://[^/\s]+(/parola-noua/\S+)", mail.outbox[-1].body).group(1)

    def test_linkul_de_pe_pagina_de_login(self):
        pagina = self.client.get(reverse("instruments:login")).content.decode()
        self.assertIn(f'href="{reverse("instruments:parola_uitata")}">Forgot your password?</a>', pagina)
        self.assertEqual(self.client.get(reverse("instruments:parola_uitata")).status_code, 200)

    def test_trimite_emailul(self):
        raspuns = self.cere_link("ANA.pop@example.com")  # any capitals: still her address
        self.assertRedirects(raspuns, reverse("instruments:parola_uitata_trimis"))
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["ana.pop@example.com"])
        self.assertEqual(email.subject, "Resonance: choose a new password")
        self.assertIn("Your username is: ana", email.body)
        self.assertIn("It works for an hour, and only once", email.body)
        self.assertNotIn("&#x27;", email.body)  # plain text: nothing HTML-escaped

    def test_adresa_necunoscuta(self):
        # the same page, and no email: the form doesn't say who has an account here
        raspuns = self.cere_link("nimeni@example.com")
        self.assertRedirects(raspuns, reverse("instruments:parola_uitata_trimis"))
        self.assertEqual(len(mail.outbox), 0)

    def test_cont_dezactivat(self):
        User.objects.create_user("ion", "ion@example.com", "parola-veche-123", is_active=False)
        self.cere_link("ion@example.com")
        self.assertEqual(len(mail.outbox), 0)

    def test_adresa_gresita(self):
        raspuns = self.cere_link("nu e o adresa")
        self.assertContains(raspuns, "That isn&#x27;t an email address")
        self.assertEqual(len(mail.outbox), 0)

    def test_parola_noua(self):
        alt_browser = Client()  # Ana is logged in on another computer
        alt_browser.login(username="ana", password="parola-veche-123")
        self.assertEqual(alt_browser.get(reverse("instruments:profil")).status_code, 200)

        self.cere_link("ana.pop@example.com")
        # Django first moves the token into the session and sends the browser to .../set-password
        raspuns = self.client.get(self.link_din_email(), follow=True)
        self.assertContains(raspuns, "For the account <strong>ana</strong>")
        adresa = raspuns.redirect_chain[-1][0]
        self.assertTrue(adresa.endswith("/set-password"))

        raspuns = self.client.post(adresa, PAROLA_NOUA)
        self.assertRedirects(raspuns, f"{reverse('instruments:login')}?username=ana")
        self.assertTrue(self.client.login(username="ana", password=PAROLA_NOUA["new_password1"]))
        self.assertFalse(self.client.login(username="ana", password="parola-veche-123"))
        # the other computer is logged out: its session was tied to the old password
        self.assertRedirects(
            alt_browser.get(reverse("instruments:profil")),
            f"{reverse('instruments:login')}?next={reverse('instruments:profil')}",
        )

    def test_linkul_merge_o_singura_data(self):
        self.cere_link("ana.pop@example.com")
        link = self.link_din_email()
        raspuns = self.client.get(link, follow=True)
        self.client.post(raspuns.redirect_chain[-1][0], PAROLA_NOUA)
        raspuns = self.client.get(link, follow=True)
        self.assertContains(raspuns, "This link doesn")
        self.assertContains(raspuns, reverse("instruments:parola_uitata"))

    def test_link_stricat(self):
        raspuns = self.client.get(reverse("instruments:parola_noua", args=["MQ", "nu-e-un-token"]), follow=True)
        self.assertContains(raspuns, "This link doesn")

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_link_expirat(self):
        # a timeout below zero: every link is already older than it
        self.cere_link("ana.pop@example.com")
        raspuns = self.client.get(self.link_din_email(), follow=True)
        self.assertContains(raspuns, "This link doesn")

    def test_parola_respecta_regulile(self):
        self.cere_link("ana.pop@example.com")
        raspuns = self.client.get(self.link_din_email(), follow=True)
        raspuns = self.client.post(raspuns.redirect_chain[-1][0], {"new_password1": "123", "new_password2": "123"})
        self.assertEqual(raspuns.status_code, 200)  # the form again, with the reasons
        self.assertTrue(self.client.login(username="ana", password="parola-veche-123"))

    def test_cont_facut_cu_google(self):
        # no password: Django's own form would skip it; this one sends the email, saying how she signs in
        maria = User.objects.create_user("maria", "maria@gmail.com", google_id="12345")
        maria.set_unusable_password()
        maria.save()
        self.cere_link("maria@gmail.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("you sign in with Google, and that still works", mail.outbox[0].body)
        raspuns = self.client.get(self.link_din_email(), follow=True)
        self.client.post(raspuns.redirect_chain[-1][0], PAROLA_NOUA)
        self.assertTrue(self.client.login(username="maria", password=PAROLA_NOUA["new_password1"]))
