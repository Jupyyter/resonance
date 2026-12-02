"""Sign in with Google. Run with the others:  python manage.py test instruments

Google's servers aren't called: _date_google, the one function that talks to them, is replaced with
one that returns what Google would send. Everything around it runs for real.
"""
import base64
import hashlib
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import views_google

ID_TEST = "id-de-test.apps.googleusercontent.com"


def date_google(**schimbari):
    """What Google's ID token says about a person (its "claims")."""
    date = {
        "sub": "112233445566778899",
        "email": "Ana.Pop@gmail.com",
        "email_verified": True,
        "given_name": "Ana",
        "family_name": "Pop",
    }
    date.update(schimbari)
    return date


@override_settings(GOOGLE_CLIENT_ID=ID_TEST, GOOGLE_CLIENT_SECRET="secret-de-test")
class GoogleTest(TestCase):
    def porneste(self, **date_formular):
        """Presses the button: returns the state that went to Google."""
        raspuns = self.client.post("/login/google", date_formular)
        self.assertEqual(raspuns.status_code, 302)
        return parse_qs(urlparse(raspuns["Location"]).query)["state"][0]

    def intoarce(self, date=None, **parametri):
        """Google sends the browser back, with these details about the person."""
        with mock.patch.object(views_google, "_date_google", return_value=date or date_google()), redirect_stdout(StringIO()):
            return self.client.get("/login/google/inapoi", {"code": "cod-unic", **parametri})

    def logat(self):
        return self.client.session.get("_auth_user_id")

    def test_butonul_apare_doar_cand_e_configurat(self):
        pagina = self.client.get("/login").content.decode()
        self.assertIn("Sign in with Google", pagina)
        self.assertIn('formaction="/login/google"', pagina)
        self.assertIn("Sign up with Google", self.client.get("/inregistrare").content.decode())
        with override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET=""):
            self.assertNotIn("Sign in with Google", self.client.get("/login").content.decode())

    def test_g_ul_lui_google(self):
        """The "G" as the page gets it: missing, on its own, or as Google's round icon button."""
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        def pagina_cu(continut):
            with tempfile.TemporaryDirectory() as dosar:
                cale = None
                if continut is not None:
                    cale = Path(dosar) / "google-g.svg"
                    cale.write_text(continut)
                with patch("instruments.templatetags.conectare.finders.find", return_value=cale and str(cale)), \
                        self.settings(DEBUG=True):
                    return self.client.get("/login").content.decode()

        # missing: no broken picture, and a note for the developer
        pagina = pagina_cu(None)
        self.assertNotIn('src="/static/imagini/google-g.svg"', pagina)
        self.assertIn("is missing from the Google button", pagina)
        # the "G" on its own, filling its file: shown as it is, in the logo's square
        simplu = '<svg viewBox="0 0 20 20"><path d="M0 0h1"/><defs><clipPath id="c"><rect width="20" height="20"/></clipPath></defs></svg>'
        pagina = pagina_cu(simplu)
        self.assertIn('<span class="logo-extern"><img src="/static/imagini/google-g.svg" width="24" height="24" alt=""></span>', pagina)
        self.assertNotIn("is missing", pagina)
        # Google's round icon button, 40 units square: drawn twice the square, only the middle seen.
        # Its circle can be a <rect>, a <circle> or a <path> (Google's own file draws it as a path).
        decupat = 'class="logo-extern logo-decupat"><img src="/static/imagini/google-g.svg" width="48" height="48"'
        for buton in (
            '<svg width="40" height="40"><rect x="0.5" y="0.5" width="39" height="39" rx="19.5" stroke="#747775"/><path d="M0 0h1"/></svg>',
            '<svg width="40" height="40" viewBox="0 0 40 40" fill="none"><path d="M20 0.5C30.7696 0.5 39.5 9.23 39.5 20Z" fill="white"/>'
            '<path d="M20 0.5C30.7696 0.5 39.5 9.23 39.5 20Z" stroke="#747775"/><mask id="m"><path d="M29.4 18.2H20Z"/></mask></svg>',
            "<svg viewBox='0 0 40 40'><circle cx='20' cy='20' r='19.5'/></svg>",
        ):
            with self.subTest(buton=buton[:60]):
                self.assertIn(decupat, pagina_cu(buton))
        # the file in the project is Google's icon button
        from .templatetags.conectare import g_google
        self.assertEqual(g_google(), "buton")

    def test_butonul_trimite_la_google(self):
        raspuns = self.client.post("/login/google", {"pastreaza": "on", "next": "/produse"})
        adresa = urlparse(raspuns["Location"])
        parametri = {k: v[0] for k, v in parse_qs(adresa.query).items()}
        self.assertEqual(f"{adresa.scheme}://{adresa.netloc}{adresa.path}", "https://accounts.google.com/o/oauth2/v2/auth")
        self.assertEqual(parametri["client_id"], ID_TEST)
        self.assertEqual(parametri["redirect_uri"], "http://testserver/login/google/inapoi")
        self.assertEqual(parametri["scope"], "openid email profile")
        self.assertEqual(parametri["code_challenge_method"], "S256")
        flux = self.client.session["google"]
        self.assertEqual(parametri["state"], flux["state"])
        # PKCE: Google gets the hash of the secret, never the secret
        hash_ = base64.urlsafe_b64encode(hashlib.sha256(flux["verificator"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(parametri["code_challenge"], hash_)
        self.assertNotIn(flux["verificator"], raspuns["Location"])
        self.assertEqual((flux["pastreaza"], flux["next"]), (True, "/produse"))

    def test_doar_post(self):
        self.assertEqual(self.client.get("/login/google").status_code, 405)  # a link can't start it

    def test_cont_nou(self):
        state = self.porneste()
        raspuns = self.intoarce(state=state)
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)  # nothing else to fill in now
        ana = get_user_model().objects.get(google_id="112233445566778899")
        self.assertEqual((ana.username, ana.email, ana.first_name, ana.last_name), ("ana.pop", "ana.pop@gmail.com", "Ana", "Pop"))
        self.assertFalse(ana.has_usable_password())  # logs in with Google; no password to guess
        self.assertEqual(self.logat(), str(ana.pk))
        self.assertEqual(self.client.session["cont"]["utilizator"]["email"], "ana.pop@gmail.com")  # the profile's session copy

    def test_pastrat_logat_ca_la_formular(self):
        self.intoarce(state=self.porneste(pastreaza="on"))
        self.assertEqual(self.client.session.get_expiry_age(), 24 * 60 * 60)
        self.client.post("/logout")
        self.intoarce(state=self.porneste())
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_contul_existent_se_leaga_prin_email(self):
        User = get_user_model()
        ana = User.objects.create_user("ana", "ana.pop@gmail.com", "parola-lunga-123")
        raspuns = self.intoarce(state=self.porneste(next="/produse"))
        self.assertRedirects(raspuns, "/produse", fetch_redirect_response=False)
        ana.refresh_from_db()
        self.assertEqual(ana.google_id, "112233445566778899")
        self.assertEqual(User.objects.count(), 1)  # no second account
        self.assertTrue(ana.check_password("parola-lunga-123"))  # the password still works

    def test_a_doua_oara_dupa_id_chiar_daca_emailul_s_a_schimbat(self):
        self.intoarce(state=self.porneste())
        self.client.post("/logout")
        raspuns = self.intoarce(date_google(email="ana@exemplu.ro"), state=self.porneste())
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_nume_de_utilizator_ocupat(self):
        get_user_model().objects.create_user("ana.pop", "alta@exemplu.ro", "parola-lunga-123")
        self.intoarce(state=self.porneste())
        self.assertTrue(get_user_model().objects.filter(username="ana.pop2").exists())

    def test_refuzuri(self):
        User = get_user_model()
        cazuri = [
            ("a state that isn't this session's", {}, {"state": "inventat"}, "start on this page"),
            ("cancelled on Google's page", {}, {"error": "access_denied"}, "cancelled"),
            ("email not verified by Google", {"email_verified": False}, {}, "isn&#x27;t verified"),
        ]
        for nume, schimbari, parametri, mesaj in cazuri:
            with self.subTest(nume):
                state = self.porneste()
                raspuns = self.intoarce(date_google(**schimbari), **{"state": state, **parametri})
                self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
                self.assertIsNone(self.logat())
                self.assertContains(self.client.get("/login"), mesaj)
        self.assertFalse(User.objects.exists())
        # the state is used once: the same answer, sent again, is refused
        state = self.porneste()
        self.intoarce(state=state)
        self.client.post("/logout")
        self.assertIsNone(self.logat())
        self.assertRedirects(self.intoarce(state=state), "/login", fetch_redirect_response=False)

    def test_email_legat_de_alt_cont_google(self):
        get_user_model().objects.create_user("ana", "ana.pop@gmail.com", "parola-lunga-123", google_id="alt-id")
        raspuns = self.intoarce(state=self.porneste())
        self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
        self.assertIsNone(self.logat())

    def test_cont_dezactivat(self):
        get_user_model().objects.create_user("ana", "ana.pop@gmail.com", "parola-lunga-123", is_active=False)
        self.intoarce(state=self.porneste())
        self.assertIsNone(self.logat())

    def test_google_nu_raspunde(self):
        import requests

        state = self.porneste()
        with mock.patch.object(views_google, "_date_google", side_effect=requests.ConnectionError), redirect_stdout(StringIO()):
            raspuns = self.client.get("/login/google/inapoi", {"code": "x", "state": state})
        self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
        self.assertIsNone(self.logat())

    def test_contul_facut_cu_google_isi_poate_pune_parola(self):
        self.intoarce(state=self.porneste())
        pagina = self.client.get("/profil/parola").content.decode()
        self.assertIn("Set a password", pagina)
        self.assertNotIn("old_password", pagina)
        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/profil/parola", {"new_password1": "o-parola-noua-77", "new_password2": "o-parola-noua-77"})
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
        self.assertTrue(get_user_model().objects.get(username="ana.pop").check_password("o-parola-noua-77"))
        self.assertIn("Change your password", self.client.get("/profil/parola").content.decode())  # now it has one
