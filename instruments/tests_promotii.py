"""Lab 7, task 2: the product views each account keeps, and promotions emailed by category.

    python manage.py test instruments.tests_promotii
"""
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from . import promotii
from .models import Brand, Category, Distributor, Instrument, Promotie, Vizualizare

User = get_user_model()


@override_settings(VIZUALIZARI_PASTRATE=5, PROMOTII_VIZUALIZARI_MINIME=2, STRIPE_SECRET_KEY="")
class PromotiiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        # categories named like the sample ones, so they have email templates
        cls.chitare = Category.objects.create(name="Electric guitars", description="x", display_order=1)
        cls.basuri = Category.objects.create(name="Basses", description="x", display_order=2)
        cls.fara_sablon = Category.objects.create(name="Harps", description="x", display_order=3)

        def instrument(nume, categorie):
            return Instrument.objects.create(name=nume, description="x", price=1000, stock=5, category=categorie,
                                             brand=brand, distributor=distribuitor)

        cls.ghitare = [instrument(f"Guitar {i}", cls.chitare) for i in range(1, 7)]
        cls.bas = instrument("Bass 1", cls.basuri)
        cls.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana")
        cls.ion = User.objects.create_user("ion", "ion@example.com", "parola-lunga-123")
        cls.site = User.objects.create_user("site", "site@example.com", "parola-lunga-123")
        cls.site.groups.add(Group.objects.get(name="Administratori_site"))

    def vede(self, utilizator, *instrumente):
        self.client.force_login(utilizator)
        with redirect_stdout(StringIO()):
            for instrument in instrumente:
                self.client.get(f"/produse/{instrument.pk}")
        self.client.logout()

    def promotie(self, **altele):
        self.client.force_login(self.site)
        date_ = {"nume": "Winter setup week", "zile": "7", "subiect": "Set up for winter", "mesaj": "Free setup this week.",
                 "categorii": [self.chitare.pk, self.basuri.pk], "vizualizari_minime": "2", **altele}
        with redirect_stdout(StringIO()):
            return self.client.post("/promotii", date_, follow=True)

    # ---------- the views ----------

    def test_se_salveaza_doar_pe_pagina_produsului(self):
        self.vede(self.ana, self.ghitare[0])
        self.assertEqual(list(Vizualizare.objects.values_list("utilizator__username", "instrument__name")), [("ana", "Guitar 1")])
        with redirect_stdout(StringIO()):
            self.client.get(f"/produse/{self.ghitare[1].pk}")  # not logged in: nobody to save it for
            self.client.force_login(self.ana)
            self.client.get("/produse")  # a listing isn't a view
        self.assertEqual(Vizualizare.objects.count(), 1)

    def test_doar_ultimele_n(self):
        self.vede(self.ana, *self.ghitare)  # 6 instruments, N = 5
        ramase = list(Vizualizare.objects.filter(utilizator=self.ana).order_by("data").values_list("instrument__name", flat=True))
        self.assertEqual(ramase, ["Guitar 2", "Guitar 3", "Guitar 4", "Guitar 5", "Guitar 6"])  # the oldest went

    def test_din_nou_acelasi_instrument_trece_in_fata(self):
        self.vede(self.ana, self.ghitare[0], self.ghitare[1], self.ghitare[0])
        self.assertEqual(Vizualizare.objects.filter(utilizator=self.ana).count(), 2)  # one row per instrument
        self.assertEqual(Vizualizare.objects.filter(utilizator=self.ana).first().instrument, self.ghitare[0])  # the newest

    # ---------- the page ----------

    def test_pagina_doar_cu_permisiune(self):
        self.client.force_login(self.ana)
        self.assertContains(self.client.get("/promotii"), "Error: promotions", status_code=403)
        self.client.cookies["django_language"] = "ro"
        raspuns = self.client.get("/promotii")
        self.assertContains(raspuns, "Eroare promoții", status_code=403)
        self.client.force_login(self.site)
        pagina = self.client.get("/promotii")
        self.assertEqual(pagina.status_code, 200)
        # only the categories with a template, all ticked to start with
        alegeri = pagina.context["form"].fields["categorii"].queryset
        self.assertEqual(set(alegeri), {self.chitare, self.basuri})
        self.assertEqual(set(pagina.context["form"]["categorii"].value()), {self.chitare.pk, self.basuri.pk})

    def test_categoria_fara_sablon_e_refuzata(self):
        raspuns = self.promotie(categorii=[self.fara_sablon.pk])
        self.assertContains(raspuns, "That category has no email template.")
        self.assertFalse(Promotie.objects.exists())

    def test_vizualizari_mai_putine_decat_n(self):
        self.assertContains(self.promotie(vizualizari_minime="5"), "Between 1 and 4")
        self.assertContains(self.promotie(vizualizari_minime="0"), "Between 1 and 4")

    # ---------- who gets it, and the emails ----------

    def test_trimite_cui_a_vazut_destule(self):
        self.vede(self.ana, *self.ghitare[:3])  # 3 guitars: gets the guitars' email
        self.vede(self.ion, self.ghitare[0], self.bas)  # 1 guitar, 1 bass: under K=2 for both
        mail.outbox.clear()
        raspuns = self.promotie()
        self.assertContains(raspuns, "1 email went out (Electric guitars: 1)")
        promotie = Promotie.objects.get()
        self.assertEqual(promotie.trimise, 1)
        self.assertEqual(set(promotie.categorii.all()), {self.chitare, self.basuri})
        self.assertAlmostEqual(promotie.data_expirare - promotie.data_creare, timedelta(days=7), delta=timedelta(seconds=1))
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual((email.to, email.subject), (["ana@example.com"], "Set up for winter"))
        self.assertEqual((email.content_subtype, getattr(email, "alternatives", [])), ("plain", []))  # text only, no HTML
        for text in ("Hello Ana", "Free setup this week.", "electric guitars", "Guitar 1", "Winter setup week lasts until",
                     "/categorii/Electric%20guitars", "/oferte/dezabonare/"):
            self.assertIn(text, email.body)

    def test_un_singur_send_mass_mail_pentru_toate(self):
        self.vede(self.ana, *self.ghitare[:2])
        self.vede(self.ion, self.ghitare[0], self.ghitare[1])
        with mock.patch("instruments.promotii.send_mass_mail", return_value=2) as trimite:
            self.promotie()
        trimite.assert_called_once()
        emailuri = trimite.call_args.args[0]
        self.assertEqual(sorted(e[3][0] for e in emailuri), ["ana@example.com", "ion@example.com"])  # one each, one per tuple

    def test_fara_cei_care_nu_pot_primi(self):
        self.vede(self.ana, *self.ghitare[:2])
        self.vede(self.ion, *self.ghitare[:2])
        User.objects.filter(pk=self.ana.pk).update(primeste_oferte=False)  # turned them off
        User.objects.filter(pk=self.ion.pk).update(email_confirmat=False)  # email not confirmed
        mail.outbox.clear()
        self.assertContains(self.promotie(), "nobody qualifies for it yet")
        self.assertEqual(len(mail.outbox), 0)

    def test_k_ales_in_formular(self):
        self.vede(self.ion, self.ghitare[0])
        mail.outbox.clear()
        self.promotie(vizualizari_minime="1")
        self.assertEqual([e.to for e in mail.outbox], [["ion@example.com"]])

    def test_dezabonarea(self):
        link = promotii.link_dezabonare(self.ana)
        raspuns = self.client.get(link.replace("http://127.0.0.1:8000", ""))
        self.assertContains(raspuns, "No more offers by email")
        self.assertFalse(User.objects.get(pk=self.ana.pk).primeste_oferte)
        self.assertEqual(self.client.get("/oferte/dezabonare/inventat").status_code, 404)

    def test_sabloanele_au_variabilele(self):
        # every template the sample categories use exists, and gives the subject and the end date
        for nume in ("Electric guitars", "Acoustic guitars", "Basses", "Keyboards and synthesizers",
                     "Drums and percussion", "Studio and live gear"):
            sablon = promotii.sablon(Category(name=nume))
            self.assertIsNotNone(sablon, nume)
            text = sablon.render({"subiect": "SUBIECT", "data_expirare": "DATA", "nume_promotie": "P", "mesaj": "M",
                                  "nume_client": "Ana", "instrumente": [], "link": "L", "link_dezabonare": "D",
                                  "companie": {"name": "Resonance"}})
            self.assertTrue(text.startswith("SUBIECT"), nume)
            self.assertIn("DATA", text)
            self.assertIn("D", text)
            self.assertNotIn("<", text)  # plain text

    def test_promotie_expira_dupa_creare(self):
        from django.core.exceptions import ValidationError

        acum = timezone.now()
        with self.assertRaises(ValidationError):
            Promotie(nume="x", subiect="x", mesaj="x", vizualizari_minime=2, data_creare=acum, data_expirare=acum).full_clean()
