"""Sign in with GitHub. Run with the others:  python manage.py test instruments

GitHub's servers aren't called. Most tests replace _date_github, the one function that talks to
GitHub, with one that returns what GitHub would send; test_cererile_catre_github checks that
function itself, with requests replaced instead.
"""
import base64
import hashlib
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock
from urllib.parse import parse_qs, urlparse

import requests
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings

from . import views_github

ID_TEST = "Iv1.idtest123"


def persoana(**schimbari):
    """What GitHub's GET /user says about a person (the fields the site uses)."""
    date = {"id": 583231, "login": "Ana-Pop", "name": "Ana Maria Pop"}
    date.update(schimbari)
    return date


def emailuri(*adrese):
    """What GET /user/emails says: (email, primary, verified) for each address."""
    adrese = adrese or (("Ana.Pop@gmail.com", True, True),)
    return [{"email": e, "primary": p, "verified": v, "visibility": None} for e, p, v in adrese]


@override_settings(GITHUB_CLIENT_ID=ID_TEST, GITHUB_CLIENT_SECRET="secret-de-test")
class GitHubTest(TestCase):
    def porneste(self, **date_formular):
        """Presses the button: returns the state that went to GitHub."""
        raspuns = self.client.post("/login/github", date_formular)
        self.assertEqual(raspuns.status_code, 302)
        return parse_qs(urlparse(raspuns["Location"]).query)["state"][0]

    def intoarce(self, p=None, e=None, **parametri):
        """GitHub sends the browser back; the API then says this about the person."""
        date = (p or persoana(), e or emailuri())
        with mock.patch.object(views_github, "_date_github", return_value=date), redirect_stdout(StringIO()):
            return self.client.get("/login/github/inapoi", {"code": "cod-unic", **parametri})

    def logat(self):
        return self.client.session.get("_auth_user_id")

    def test_butoanele_apar_doar_cand_sunt_configurate(self):
        with override_settings(GOOGLE_CLIENT_ID="g", GOOGLE_CLIENT_SECRET="g"):
            pagina = self.client.get("/login").content.decode()
            self.assertIn("Sign in with GitHub", pagina)
            self.assertIn('formaction="/login/github"', pagina)
            self.assertIn("Sign in with Google", pagina)  # both, in one row
            self.assertEqual(pagina.count('class="sau"'), 1)
            self.assertIn("Sign up with GitHub", self.client.get("/inregistrare").content.decode())
            self.assertIn("imagini/github-mark.svg", pagina)  # GitHub's own mark, in the project
        with override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET=""):
            pagina = self.client.get("/login").content.decode()
            self.assertIn("Sign in with GitHub", pagina)
            self.assertNotIn("Sign in with Google", pagina)
        with override_settings(GOOGLE_CLIENT_ID="", GITHUB_CLIENT_ID=""):
            pagina = self.client.get("/login").content.decode()
            self.assertNotIn("with GitHub", pagina)
            self.assertNotIn('class="sau"', pagina)  # no "or" with nothing after it

    def test_butonul_trimite_la_github(self):
        raspuns = self.client.post("/login/github", {"pastreaza": "on", "next": "/produse"})
        adresa = urlparse(raspuns["Location"])
        parametri = {k: v[0] for k, v in parse_qs(adresa.query).items()}
        self.assertEqual(f"{adresa.scheme}://{adresa.netloc}{adresa.path}", "https://github.com/login/oauth/authorize")
        self.assertEqual(parametri["client_id"], ID_TEST)
        self.assertEqual(parametri["redirect_uri"], "http://testserver/login/github/inapoi")
        self.assertEqual(parametri["scope"], "user:email")
        self.assertEqual(parametri["code_challenge_method"], "S256")
        flux = self.client.session["github"]
        self.assertEqual(parametri["state"], flux["state"])
        hash_ = base64.urlsafe_b64encode(hashlib.sha256(flux["verificator"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(parametri["code_challenge"], hash_)
        self.assertNotIn(flux["verificator"], raspuns["Location"])
        self.assertEqual((flux["pastreaza"], flux["next"]), (True, "/produse"))

    def test_doar_post(self):
        self.assertEqual(self.client.get("/login/github").status_code, 405)

    def test_cont_nou(self):
        raspuns = self.intoarce(state=self.porneste())
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
        ana = get_user_model().objects.get(github_id="583231")
        self.assertEqual(
            (ana.username, ana.email, ana.first_name, ana.last_name),
            ("ana-pop", "ana.pop@gmail.com", "Ana Maria", "Pop"),
        )
        self.assertFalse(ana.has_usable_password())
        self.assertEqual(self.logat(), str(ana.pk))

    def test_ce_email_se_foloseste(self):
        cazuri = [
            ("the primary one, when verified", [("alt@exemplu.ro", False, True), ("ana@exemplu.ro", True, True)], "ana@exemplu.ro"),
            ("a verified one, if the primary isn't", [("ana@exemplu.ro", True, False), ("alt@exemplu.ro", False, True)], "alt@exemplu.ro"),
            ("never GitHub's forwarding address", [("583231+ana@users.noreply.github.com", True, True), ("alt@exemplu.ro", False, True)], "alt@exemplu.ro"),
            ("none verified", [("ana@exemplu.ro", True, False)], None),
        ]
        for nume, adrese, asteptat in cazuri:
            with self.subTest(nume):
                self.assertEqual(views_github._email_verificat(emailuri(*adrese)), asteptat)

    def test_fara_email_verificat(self):
        raspuns = self.intoarce(e=emailuri(("ana@exemplu.ro", True, False)), state=self.porneste())
        self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
        self.assertIsNone(self.logat())
        self.assertContains(self.client.get("/login"), "no verified email")
        self.assertFalse(get_user_model().objects.exists())

    def test_nume_din_github(self):
        cazuri = [("Ana Maria Pop", ("Ana Maria", "Pop")), ("Ana", ("Ana", "")), (None, ("", "")), ("  ", ("", ""))]
        for nume, asteptat in cazuri:
            with self.subTest(nume):
                self.assertEqual(views_github._prenume_si_nume(nume), asteptat)

    def test_acelasi_cont_ca_cu_google(self):
        # made with Google first; GitHub has the same verified email → one account, both linked
        User = get_user_model()
        ana = User.objects.create_user("ana.pop", "ana.pop@gmail.com", google_id="g-123")
        raspuns = self.intoarce(state=self.porneste(next="/produse"))
        self.assertRedirects(raspuns, "/produse", fetch_redirect_response=False)
        ana.refresh_from_db()
        self.assertEqual((ana.google_id, ana.github_id), ("g-123", "583231"))
        self.assertEqual(User.objects.count(), 1)

    def test_a_doua_oara_dupa_id(self):
        self.intoarce(state=self.porneste())
        self.client.post("/logout")
        raspuns = self.intoarce(persoana(login="alt-login"), emailuri(("nou@exemplu.ro", True, True)), state=self.porneste())
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_refuzuri(self):
        cazuri = [
            ("a state that isn't this session's", {"state": "inventat"}, "start on this page"),
            ("cancelled on GitHub's page", {"error": "access_denied"}, "cancelled"),
        ]
        for nume, parametri, mesaj in cazuri:
            with self.subTest(nume):
                state = self.porneste()
                raspuns = self.intoarce(**{"state": state, **parametri})
                self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
                self.assertIsNone(self.logat())
                self.assertContains(self.client.get("/login"), mesaj)
        self.assertFalse(get_user_model().objects.exists())

    def test_email_legat_de_alt_cont_github(self):
        get_user_model().objects.create_user("ana", "ana.pop@gmail.com", "parola-lunga-123", github_id="999")
        raspuns = self.intoarce(state=self.porneste())
        self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
        self.assertIsNone(self.logat())

    def test_github_nu_raspunde(self):
        for eroare in (requests.ConnectionError, KeyError("access_token")):
            with self.subTest(eroare=eroare):
                state = self.porneste()
                with mock.patch.object(views_github, "_date_github", side_effect=eroare), redirect_stdout(StringIO()):
                    raspuns = self.client.get("/login/github/inapoi", {"code": "x", "state": state})
                self.assertRedirects(raspuns, "/login", fetch_redirect_response=False)
                self.assertIsNone(self.logat())

    def test_cererile_catre_github(self):
        cerere = RequestFactory().get("/login/github/inapoi")
        token = mock.Mock(**{"json.return_value": {"access_token": "gho_test", "token_type": "bearer"}})
        raspunsuri_api = [mock.Mock(**{"json.return_value": persoana()}), mock.Mock(**{"json.return_value": emailuri()})]
        with mock.patch.object(views_github.requests, "post", return_value=token) as post, mock.patch.object(
            views_github.requests, "get", side_effect=raspunsuri_api
        ) as get:
            self.assertEqual(views_github._date_github(cerere, "cod", "secretul-pkce"), (persoana(), emailuri()))
        trimis = post.call_args.kwargs
        self.assertEqual(post.call_args.args[0], "https://github.com/login/oauth/access_token")
        self.assertEqual(trimis["data"]["code_verifier"], "secretul-pkce")
        self.assertEqual(trimis["data"]["redirect_uri"], "http://testserver/login/github/inapoi")
        self.assertEqual(trimis["headers"]["Accept"], "application/json")
        self.assertEqual([c.args[0] for c in get.call_args_list], ["https://api.github.com/user", "https://api.github.com/user/emails"])
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer gho_test")
        # a refused code: GitHub answers 200 with "error", no token
        token.json.return_value = {"error": "bad_verification_code"}
        with mock.patch.object(views_github.requests, "post", return_value=token), self.assertRaises(KeyError):
            views_github._date_github(cerere, "cod", "secretul-pkce")
