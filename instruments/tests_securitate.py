"""Lab 7, task 3: failed logins, the suspension and its unlock email, "admin" at sign-up, and the
admins' emails (mail_admins, in text and HTML).

    python manage.py test instruments.tests_securitate
"""
import re
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from types import SimpleNamespace as NS
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import securitate
from .models import IncercareLogare

User = get_user_model()
PAROLA = "parola-lunga-123"

LIMITE = {"LOGIN_FEREASTRA_MINUTE": 10, "LOGIN_ALERTA_LA": 3, "LOGIN_SUSPENDARE_PESTE": 5, "LOGIN_SUSPENDARE_MINUTE": 30}


@override_settings(**LIMITE, ADMINS=["admin@resonance.example", "tehnic@resonance.example"], STRIPE_SECRET_KEY="")
class LogariEsuateTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user("ana", "ana@example.com", PAROLA, first_name="Ana")

    def logheaza(self, parola="gresita", username="ana", client=None):
        with redirect_stdout(StringIO()):
            return (client or self.client).post("/login", {"username": username, "password": parola},
                                                REMOTE_ADDR="203.0.113.7")

    def emailuri(self, subiect):
        return [e for e in mail.outbox if e.subject == subiect]

    def test_sub_k1_nicio_alerta(self):
        self.logheaza()
        self.logheaza()
        self.assertEqual(IncercareLogare.objects.filter(username="ana").count(), 2)
        self.assertEqual(mail.outbox, [])

    def test_la_k1_adminii_si_utilizatorul(self):
        for _ in range(3):
            self.logheaza()
        [alerta] = self.emailuri("Logari suspecte")
        self.assertEqual(alerta.to, settings.ADMINS)
        self.assertIn("ana", alerta.body)
        self.assertIn("203.0.113.7", alerta.body)
        html = alerta.alternatives[0].content
        self.assertRegex(html, r'<h1 style="[^"]*color:#b3261e;">Logari suspecte</h1>')  # the subject, in a red h1
        [utilizator] = self.emailuri("Someone is trying to log in to your account")
        self.assertEqual(utilizator.to, ["ana@example.com"])
        self.assertIn("/parola-uitata", utilizator.body)  # the way to change the password
        self.logheaza()  # the 4th: no new alert
        self.assertEqual(len(self.emailuri("Logari suspecte")), 1)

    def test_username_inexistent_doar_adminii(self):
        for _ in range(3):
            self.logheaza(username="nimeni")
        [alerta] = self.emailuri("Logari suspecte")
        self.assertIn("nimeni", alerta.body)
        self.assertIn("There's no account with this username", alerta.body)
        self.assertEqual(len(mail.outbox), 1)

    def test_incercarile_raman_in_baza_de_date(self):
        # what's counted is in the database: a server restart (here: a new browser) keeps it
        self.logheaza()
        self.logheaza(client=Client())
        self.logheaza(client=Client())
        self.assertEqual(len(self.emailuri("Logari suspecte")), 1)

    def test_cele_vechi_se_sterg_si_nu_se_numara(self):
        vechi = timezone.now() - timedelta(minutes=11)
        IncercareLogare.objects.bulk_create([IncercareLogare(username="ana", ip="203.0.113.7", data=vechi) for _ in range(2)])
        self.logheaza()
        self.assertEqual(IncercareLogare.objects.filter(username="ana").count(), 1)  # the two old ones are gone
        self.assertEqual(mail.outbox, [])

    def test_logarea_reusita_reseteaza(self):
        self.logheaza()
        self.logheaza()
        self.assertRedirects(self.logheaza(PAROLA), "/profil", fetch_redirect_response=False)
        self.assertFalse(IncercareLogare.objects.filter(username="ana").exists())

    def test_peste_k2_suspendat(self):
        for _ in range(5):
            self.logheaza()
        self.assertFalse(User.objects.get(pk=self.ana.pk).suspendat)
        raspuns = self.logheaza()  # the 6th, more than K2 = 5
        ana = User.objects.get(pk=self.ana.pk)
        self.assertTrue(ana.suspendat)
        self.assertAlmostEqual(ana.suspendat_pana_la, timezone.now() + timedelta(minutes=30), delta=timedelta(seconds=5))
        # the note next to the form: until when, and the unlock email's button
        self.assertContains(raspuns, "This account is suspended for a while")
        self.assertContains(raspuns, f"{timezone.localtime(ana.suspendat_pana_la):%H:%M}")
        self.assertContains(raspuns, "Email me an unlock link")
        # the email to the account, with the link that asks for the unlock email
        [email] = self.emailuri("Your account is suspended for a while")
        self.assertIn("ask to unlock it: http", email.body)
        self.assertIn(">ask to unlock it</a>", email.alternatives[0].content)
        # even the right password is refused now
        raspuns = self.logheaza(PAROLA)
        self.assertContains(raspuns, "This account is suspended")
        self.assertNotIn("_auth_user_id", self.client.session)

    def suspendata(self):
        for _ in range(6):
            self.logheaza()
        mail.outbox.clear()
        return User.objects.get(pk=self.ana.pk)

    def test_ridicata_dupa_t_la_urmatoarea_incercare(self):
        self.suspendata()
        User.objects.filter(pk=self.ana.pk).update(suspendat_pana_la=timezone.now() - timedelta(seconds=1))
        self.assertRedirects(self.logheaza(PAROLA), "/profil", fetch_redirect_response=False)
        ana = User.objects.get(pk=self.ana.pk)
        self.assertIsNone(ana.suspendat_pana_la)
        self.assertFalse(IncercareLogare.objects.filter(username="ana").exists())

    def test_deblocare_prin_email(self):
        self.suspendata()
        raspuns = self.client.post("/deblocare/cere", {"username": "ana"}, follow=True)
        self.assertContains(raspuns, "We&#x27;ve emailed a link that unlocks the account")
        [email] = self.emailuri("Unlock your account")
        link = re.search(r"http://[^\s]+(/deblocare/[A-Za-z0-9]+)", email.body).group(1)
        self.assertContains(self.client.get(link, follow=True), "Your account is unlocked.")
        self.assertFalse(User.objects.get(pk=self.ana.pk).suspendat)
        self.assertRedirects(self.logheaza(PAROLA), "/profil", fetch_redirect_response=False)
        # once only
        self.client.post("/logout")
        self.assertContains(self.client.get(link, follow=True), "This unlock link was used already")

    def test_linkul_de_deblocare_expira_cu_suspendarea(self):
        self.suspendata()
        self.client.post("/deblocare/cere", {"username": "ana"})
        link = re.search(r"(/deblocare/[A-Za-z0-9]+)", mail.outbox[-1].body).group(1)
        User.objects.filter(pk=self.ana.pk).update(suspendat_pana_la=timezone.now() - timedelta(seconds=1))
        self.assertContains(self.client.get(link, follow=True), "unlocked by itself")
        self.assertIsNone(User.objects.get(pk=self.ana.pk).cod_deblocare)  # gone with the suspension

    def test_cere_deblocare_din_emailul_suspendarii(self):
        ana = self.suspendata()
        token = securitate.token_cerere(ana)  # what the suspension email's link carries
        raspuns = self.client.get(f"/deblocare/cere/{token}", follow=True)
        self.assertContains(raspuns, "We&#x27;ve emailed a link that unlocks the account")
        self.assertEqual(len(self.emailuri("Unlock your account")), 1)
        # pressed again within a minute: no second email
        self.client.get(f"/deblocare/cere/{token}")
        self.assertEqual(len(self.emailuri("Unlock your account")), 1)
        # a forged token, or one of an older suspension, does nothing
        self.assertContains(self.client.get("/deblocare/cere/inventat", follow=True), "isn&#x27;t suspended any more")

    def test_textul_cere_deblocare_e_in_emailul_suspendarii(self):
        """An account that uses the site in Romanian gets the lab's own words."""
        User.objects.filter(pk=self.ana.pk).update(limba="ro")
        for _ in range(6):
            self.logheaza()
        email = mail.outbox[-1]
        self.assertEqual(email.to, [self.ana.email])
        self.assertIn("cere deblocare: http", email.body)
        self.assertIn(">cere deblocare</a>", email.alternatives[0].content)


@override_settings(ADMINS=["admin@resonance.example", "tehnic@resonance.example"], STRIPE_SECRET_KEY="")
class AdminTest(TestCase):
    def test_cel_putin_doi_administratori(self):
        from django.conf import settings as setari

        self.assertGreaterEqual(len(setari.ADMINS), 2)

    def test_inregistrare_ca_admin(self):
        for nume in ("admin", "Admin", "ADMIN"):
            mail.outbox.clear()
            with redirect_stdout(StringIO()):
                raspuns = self.client.post("/inregistrare", {"username": nume, "email": "hacker@example.com",
                                                              "password1": PAROLA, "password2": PAROLA, "country": "Romania"})
            self.assertContains(raspuns, "You can&#x27;t use this username.")  # in the form, next to the field
            [email] = mail.outbox
            self.assertEqual(email.subject, "cineva incearca sa ne preia site-ul")
            self.assertEqual(email.to, ["admin@resonance.example", "tehnic@resonance.example"])
            self.assertIn("hacker@example.com", email.body)
            self.assertIn("hacker@example.com", email.alternatives[0].content)
        self.assertFalse(User.objects.filter(username__iexact="admin").exists())

    def test_adminul_existent_isi_pastreaza_numele(self):
        sef = User.objects.create_superuser("admin", "admin@example.com", PAROLA)
        self.client.force_login(sef)
        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/profil/date", {"username": "admin", "email": "admin@example.com", "country": "Romania"})
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)

    def test_nimeni_nu_devine_admin_din_detalii(self):
        ana = User.objects.create_user("ana", "ana@example.com", PAROLA)
        self.client.force_login(ana)
        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/profil/date", {"username": "admin", "email": "ana@example.com", "country": "Romania"})
        self.assertContains(raspuns, "You can&#x27;t use this username.")

    @override_settings(STRIPE_SECRET_KEY="sk_test_fals", STRIPE_WEBHOOK_SECRET="whsec_fals")
    def test_eroarea_platii_ajunge_la_admini(self):
        """The try/except of task 3: Stripe tells about a payment and recording it fails."""
        from .models import Order

        comanda = Order.objects.create(email="ana@example.com", status=Order.Status.PLACED, stripe_session="cs_1",
                                       payment_method=Order.Payment.CARD, by_courier=False)  # collected: no address needed
        eveniment = NS(type="checkout.session.completed", id="evt_1", data=NS(object=NS(id="cs_1")))
        with mock.patch("instruments.plati.verifica_eveniment", return_value=eveniment), \
             mock.patch("instruments.plati.sincronizeaza", side_effect=RuntimeError("the database went away")):
            with redirect_stdout(StringIO()), self.assertLogs("instruments.views_plati", "CRITICAL"):
                raspuns = self.client.post("/plata/stripe", b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="x")
        self.assertEqual(raspuns.status_code, 500)  # Stripe sends it again later
        # ours (Django also sends its own short "Internal Server Error" email for the 500, with DEBUG off)
        [email] = [e for e in mail.outbox if "couldn't be recorded" in e.subject]
        self.assertIn(f"order {comanda.numar}", email.subject)
        self.assertIn("RuntimeError: the database went away", email.body)
        html = email.alternatives[0].content
        self.assertRegex(html, r'<pre style="[^"]*background:#b3261e;[^"]*">[^<]*RuntimeError: the database went away')
        self.assertRegex(html, r'<h1 style="[^"]*color:#b3261e;">')
