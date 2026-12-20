"""Lab 8: the 403 page, the staff's groups and what they open, the offer's banner and permission,
and blocking accounts (moderators).

    python manage.py test instruments.tests_permisiuni
"""
from contextlib import redirect_stdout
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.test import TestCase, override_settings

from . import versiuni

User = get_user_model()
PAROLA = "parola-lunga-123"


def in_grup(utilizator, nume):
    utilizator.groups.add(Group.objects.get(name=nume))
    return utilizator


class CuConturi(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user("ana", "ana@example.com", PAROLA, first_name="Ana")
        cls.produse = in_grup(User.objects.create_user("produse", "p@example.com", PAROLA), "Administratori_produse")
        cls.site = in_grup(User.objects.create_user("site", "s@example.com", PAROLA), "Administratori_site")
        cls.moderator = in_grup(User.objects.create_user("moderator", "m@example.com", PAROLA), "Moderatori")

    def get(self, adresa, **extra):
        with redirect_stdout(StringIO()):
            return self.client.get(adresa, **extra)

    def in_romana(self):
        """The pages with the texts the lab dictates: the site's Romanian version has them word for word."""
        self.client.cookies["django_language"] = "ro"


@override_settings(N_MAX_403=3)
class Pagina403Test(CuConturi):
    def setUp(self):
        self.in_romana()

    def test_in_engleza(self):
        self.client.cookies["django_language"] = "en"
        raspuns = self.get("/interzis")
        self.assertContains(raspuns, "<h1>Error 403</h1>", status_code=403, html=True)
        self.assertNotContains(raspuns, "Salut", status_code=403)

    def test_anonim(self):
        raspuns = self.get("/interzis")
        self.assertEqual(raspuns.status_code, 403)
        self.assertContains(raspuns, "Salut preastimate anonim", status_code=403)
        self.assertContains(raspuns, "<h1>Eroare 403</h1>", status_code=403, html=True)  # titlu empty
        self.assertContains(raspuns, "Nu ai voie să accesezi", status_code=403)

    def test_logat(self):
        self.client.force_login(self.ana)
        self.assertContains(self.get("/interzis"), "Salut ana", status_code=403)

    def test_numarul_din_sesiune_si_avertismentul(self):
        for numar in range(1, 5):
            raspuns = self.get("/interzis")
            self.assertEqual(raspuns.context["accesari_403"], numar)
        self.assertContains(raspuns, "ai ajuns de <strong>4</strong> ori", status_code=403)
        self.assertContains(raspuns, 'class="avertisment-403"', status_code=403)  # 4 > N_MAX_403 = 3, in red
        self.client.logout()  # a new session counts from the start
        self.assertNotContains(self.get("/interzis"), "avertisment-403", status_code=403)

    def test_permission_denied_oriunde(self):
        # handler403: the admin refusing a moderator the password page lands on the same template
        self.client.force_login(self.moderator)
        raspuns = self.get(f"/admin/instruments/user/{self.ana.pk}/password/")
        self.assertContains(raspuns, "Eroare 403", status_code=403)


class GrupuriTest(CuConturi):
    def test_grupurile_si_drepturile_lor(self):
        produse = set(Group.objects.get(name="Administratori_produse").permissions.values_list("codename", flat=True))
        self.assertEqual(produse, {"add_instrument", "change_instrument", "delete_instrument", "view_instrument"})
        self.assertEqual(Group.objects.get(name="Administratori_site").permissions.count(), Permission.objects.count())
        moderatori = set(Group.objects.get(name="Moderatori").permissions.values_list("codename", flat=True))
        self.assertEqual(moderatori, {"view_user", "change_user", "blocheaza_utilizatori"})

    def test_grupul_face_contul_staff(self):
        for utilizator in (self.produse, self.site, self.moderator):
            self.assertTrue(User.objects.get(pk=utilizator.pk).is_staff, utilizator.username)
        self.assertFalse(User.objects.get(pk=self.ana.pk).is_staff)
        # from the group's side too
        Group.objects.get(name="Moderatori").user_set.add(self.ana)
        self.assertTrue(User.objects.get(pk=self.ana.pk).is_staff)

    def test_adaugarea_de_instrumente(self):
        for cine in (None, self.ana, self.moderator):
            self.client.logout()
            if cine:
                self.client.force_login(cine)
            self.in_romana()  # logging out cleared it
            raspuns = self.get("/produse/adauga")
            self.assertContains(raspuns, "Eroare adaugare produse", status_code=403)
            self.assertContains(raspuns, "Nu ai voie să adaugi instrumente muzicale", status_code=403)
        self.client.force_login(self.produse)
        self.assertEqual(self.get("/produse/adauga").status_code, 200)

    def test_info_si_log_doar_administratorii_site(self):
        for cine in (None, self.ana, self.produse, self.moderator):
            self.client.logout()
            if cine:
                self.client.force_login(cine)
            for adresa in ("/info", "/log", "/accesare1"):
                self.assertEqual(self.get(adresa).status_code, 403, (cine, adresa))
        self.client.force_login(self.site)
        self.assertEqual(self.get("/info").status_code, 200)
        self.assertEqual(self.get("/log").status_code, 200)

    def test_linkurile_din_meniu_doar_cui_are_drept(self):
        anonim = self.get("/").content.decode()
        for text in ('href="/info"', 'href="/log"', 'href="/produse/adauga"'):
            self.assertNotIn(text, anonim)
        self.client.force_login(self.ana)
        client = self.get("/").content.decode()
        self.assertNotIn('href="/info"', client)
        self.assertNotIn(">Site<", client)  # a customer has no staff pages: no Site entry at all
        self.client.force_login(self.produse)
        produse = self.get("/").content.decode()
        self.assertIn('href="/produse/adauga"', produse)
        self.assertNotIn('href="/info"', produse)
        self.client.force_login(self.site)
        site = self.get("/").content.decode()
        for text in ('href="/info"', 'href="/log"', 'href="/produse/adauga"', 'href="/promotii"'):
            self.assertIn(text, site)

    def test_conturile_demo(self):
        from django.core.management import call_command

        iesire = StringIO()
        call_command("conturi_demo", "--parola", "o-parola-de-proba-9", stdout=iesire)
        for username, grup in (("produse", "Administratori_produse"), ("site", "Administratori_site"), ("moderator", "Moderatori")):
            utilizator = User.objects.get(username=username)
            self.assertTrue(utilizator.check_password("o-parola-de-proba-9"))
            self.assertTrue(utilizator.groups.filter(name=grup).exists())
            self.assertTrue(utilizator.is_staff and utilizator.email_confirmat)
        self.assertFalse(User.objects.get(username="client").is_staff)
        self.assertIn("o-parola-de-proba-9", iesire.getvalue())

    def test_adminul_arata_campurile_noi(self):
        # lab 8, task 2: the page after adding a user has the added fields too
        sef = User.objects.create_superuser("sef", "sef@example.com", PAROLA)
        self.client.force_login(sef)
        pagina = self.get(f"/admin/instruments/user/{self.ana.pk}/change/")
        for camp in ("phone", "street", "email_confirmat", "primeste_oferte", "suspendat_pana_la_0", "blocat"):
            self.assertContains(pagina, f'name="{camp}"')  # a date and time is two boxes: _0 and _1
        self.assertContains(self.get("/admin/instruments/user/add/"), 'name="password1"')


class OfertaTest(CuConturi):
    """The banner is only on the site's lab version (versiuni.py): the home page of the normal one has
    no offer."""

    def test_bannerul_doar_pentru_cei_logati(self):
        self.client.cookies[versiuni.COOKIE] = versiuni.LABORATOR
        self.assertNotContains(self.get("/"), "data-banner-oferta")
        self.client.force_login(self.ana)
        self.assertContains(self.get("/"), "50% off offer")
        self.in_romana()
        pagina = self.get("/")
        self.assertContains(pagina, "data-banner-oferta")
        self.assertContains(pagina, "Ofertă reducere 50%")
        self.assertContains(pagina, "js/oferta.js")  # where the 30% is decided, in the browser

    def test_fara_permisiune_403(self):
        self.client.force_login(self.ana)
        self.in_romana()
        raspuns = self.get("/oferta")
        self.assertContains(raspuns, "Eroare afisare oferta", status_code=403)
        self.assertContains(raspuns, "Nu ai voie să vizualizezi oferta", status_code=403)

    def test_clickul_da_permisiunea_si_delogarea_o_ia(self):
        self.client.force_login(self.ana)
        raspuns = self.client.post("/oferta/primeste")
        self.assertRedirects(raspuns, "/oferta", fetch_redirect_response=False)
        self.assertTrue(User.objects.get(pk=self.ana.pk).has_perm("instruments.vizualizeaza_oferta"))
        self.assertContains(self.get("/oferta"), "Half price on a setup")
        self.client.post("/logout")
        self.assertFalse(User.objects.get(pk=self.ana.pk).has_perm("instruments.vizualizeaza_oferta"))
        self.client.force_login(self.ana)
        self.assertEqual(self.get("/oferta").status_code, 403)

    def test_si_la_logarea_urmatoare_dispare(self):
        # the session ran out without a log out: the next login takes it away too
        self.ana.user_permissions.add(Permission.objects.get(codename="vizualizeaza_oferta"))
        with redirect_stdout(StringIO()):
            self.client.post("/login", {"username": "ana", "password": PAROLA})
        self.assertFalse(User.objects.get(pk=self.ana.pk).has_perm("instruments.vizualizeaza_oferta"))

    def test_doar_prin_post_si_logat(self):
        self.assertEqual(self.client.post("/oferta/primeste").status_code, 302)  # to the login page
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get("/oferta/primeste").status_code, 405)


class BlocareTest(CuConturi):
    def test_data_si_emailurile(self):
        with self.captureOnCommitCallbacks(execute=True):
            ana = User.objects.get(pk=self.ana.pk)
            ana.blocat = True
            ana.save()
        ana.refresh_from_db()
        self.assertIsNotNone(ana.data_blocarii)
        self.assertEqual([e.subject for e in mail.outbox], ["Your account is blocked"])
        with self.captureOnCommitCallbacks(execute=True):
            ana = User.objects.get(pk=self.ana.pk)
            ana.blocat = False
            ana.save()
        ana.refresh_from_db()
        self.assertIsNone(ana.data_blocarii)
        self.assertEqual(mail.outbox[-1].subject, "Your account is unblocked")
        # saving again without changing it: no new email
        with self.captureOnCommitCallbacks(execute=True):
            User.objects.get(pk=self.ana.pk).save()
        self.assertEqual(len(mail.outbox), 2)

    def test_nu_se_poate_loga(self):
        User.objects.filter(pk=self.ana.pk).update(blocat=True)
        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/login", {"username": "ana", "password": PAROLA})
        self.assertContains(raspuns, "Your account has been blocked by a moderator")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_cel_logat_e_scos_afara(self):
        self.client.force_login(self.ana)
        User.objects.filter(pk=self.ana.pk).update(blocat=True)
        raspuns = self.get("/", follow=True)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(raspuns, "you were logged out")

    def test_moderatorul_in_admin(self):
        self.client.force_login(self.moderator)
        pagina = self.get(f"/admin/instruments/user/{self.ana.pk}/change/")
        # only these can be changed by a moderator
        for camp in ("first_name", "last_name", "email", "blocat"):
            self.assertContains(pagina, f'name="{camp}"')
        for camp in ("username", "phone", "is_staff", "is_superuser", "groups", "password", "email_confirmat"):
            self.assertNotContains(pagina, f'name="{camp}"')
        with redirect_stdout(StringIO()), self.captureOnCommitCallbacks(execute=True):
            raspuns = self.client.post(f"/admin/instruments/user/{self.ana.pk}/change/", {
                "first_name": "Ana", "last_name": "Pop", "email": "ana@example.com", "blocat": "on", "_save": "Save",
            })
        self.assertEqual(raspuns.status_code, 302)
        ana = User.objects.get(pk=self.ana.pk)
        self.assertTrue(ana.blocat)
        self.assertEqual(ana.last_name, "Pop")
        self.assertIsNotNone(ana.data_blocarii)
        self.assertIn("Your account is blocked", [e.subject for e in mail.outbox])
        # the list: the blocked one's row is marked, for the grey (css/admin.css)
        self.assertContains(self.get("/admin/instruments/user/"), 'class="utilizator-blocat"')

    def test_moderatorul_nu_schimba_staff_sau_parole(self):
        self.client.force_login(self.moderator)
        pagina = self.get(f"/admin/instruments/user/{self.site.pk}/change/")
        self.assertNotContains(pagina, 'name="email"')  # a staff account: only to look at
        self.assertNotContains(pagina, 'name="_save"')
        self.assertEqual(self.get(f"/admin/instruments/user/{self.ana.pk}/password/").status_code, 403)
