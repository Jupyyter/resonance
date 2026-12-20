"""The shop's look (docs/aspect.md): what the home page shows off, the header's promises, search
box and shortcuts, and the parts of an instrument's page that sit around the labs' own.

    python manage.py test instruments.tests_aspect
"""
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from . import versiuni
from .models import Brand, Category, Distributor, Instrument, InstrumentPicture


class CuVitrina(TestCase):
    """A small shop whose instruments were added a day apart: the number in a name is its day,
    1 the oldest. No tests of its own."""

    @classmethod
    def setUpTestData(cls):
        cache.clear()  # the menu's categories are kept in the cache
        cls.chitare = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar", display_order=1)
        cls.tobe = Category.objects.create(name="Drums", description="Kits.", icon="drum", display_order=2)
        cls.goala = Category.objects.create(name="Studio gear", description="Nothing yet.", icon="microphone", display_order=3)
        cls.fender = Brand.objects.create(name="Fender", country="USA", founded_year=1946)
        cls.pearl = Brand.objects.create(name="Pearl", country="Japan")
        Brand.objects.create(name="Nobody", country="USA")  # makes nothing the shop sells
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        inceput = timezone.now() - timedelta(days=10)

        def instrument(ziua, pret, categorie, **altele):
            fel, brand = ("Guitar", cls.fender) if categorie == cls.chitare else ("Drum", cls.pearl)
            altele.setdefault("image", f"instrumente/{fel.lower()}-{ziua}.webp")
            altele.setdefault("stock", 5)
            return Instrument.objects.create(
                name=f"{fel} {ziua}", description="Plays.", price=pret, category=categorie, brand=brand,
                distributor=distribuitor, date_added=inceput + timedelta(days=ziua), **altele)

        cls.i = {
            1: instrument(1, 100, cls.chitare),
            2: instrument(2, 900, cls.chitare, tags=["beginner"]),  # the dearest guitar
            3: instrument(3, 300, cls.tobe, condition="used", stock=1),  # a used one is the only one of its kind
            4: instrument(4, 400, cls.chitare, left_handed=True),
            5: instrument(5, 500, cls.chitare, weight_kg=3.6),
            6: instrument(6, 600, cls.tobe),
            7: instrument(7, 700, cls.chitare, stock=0),  # has a picture, can't be bought
            8: instrument(8, 800, cls.chitare, image=""),  # can be bought, has no picture
            9: instrument(9, 850, cls.chitare),
        }
        # the newest of all, without a picture the other way a column says so: NULL (rows added
        # with plain SQL, like the lab's random ones)
        Instrument.objects.filter(pk=cls.i[9].pk).update(image=None)

    def get(self, adresa, laborator=False):
        if laborator:
            self.client.cookies[versiuni.COOKIE] = versiuni.LABORATOR
        else:
            self.client.cookies.pop(versiuni.COOKIE, None)
        with redirect_stdout(StringIO()):  # the visit log prints every visit
            return self.client.get(adresa)


class PrimaPaginaTest(CuVitrina):
    def test_vedeta_e_cel_mai_nou_care_se_poate_cumpara_si_are_poza(self):
        pagina = self.get("/")
        self.assertEqual(pagina.context["vedeta"], self.i[6])  # 9 and 8 have no picture, 7 is sold out
        self.assertContains(pagina, f'<a class="erou-vedeta" href="/produse/{self.i[6].pk}">')
        self.assertContains(pagina, 'src="/media/instrumente/drum-6.webp"')
        self.assertContains(pagina, "Just in")
        self.assertContains(pagina, "Try it on the Drum 6")

    def test_noutatile(self):
        """The four newest with a picture after the one at the top, sold out or not."""
        pagina = self.get("/")
        self.assertEqual([i.name for i in pagina.context["noutati"]], ["Guitar 7", "Guitar 5", "Guitar 4", "Drum 3"])
        text = pagina.content.decode().split('<section id="noutati"')[1].split("</section>")[0]
        self.assertEqual(text.count('<li class="card'), 4)
        self.assertEqual(text.count("<h3"), 4)  # under the band's own <h2>
        for nume in ("Guitar 8", "Guitar 9", "Drum 6"):
            self.assertNotIn(nume, text)

    def test_pozele_categoriilor(self):
        """A tile shows the category's dearest instrument that isn't on the page already; when they
        all are, the dearest; with no picture at all, the category's icon."""
        pagina = self.get("/", laborator=True)
        categorii = {c.name: c for c in pagina.context["categorii"]}
        self.assertEqual({nume: c.numar for nume, c in categorii.items()}, {"Guitars": 7, "Drums": 2, "Studio gear": 0})
        self.assertEqual(categorii["Guitars"].poza, "instrumente/guitar-2.webp")
        self.assertEqual(categorii["Drums"].poza, "instrumente/drum-6.webp")  # both drums are on the page
        self.assertIsNone(categorii["Studio gear"].poza)
        text = pagina.content.decode().split('<ul class="dale">')[1].split("</ul>")[0]
        self.assertEqual(text.count('<li class="dala"'), 3)
        self.assertIn('<img src="/media/instrumente/guitar-2.webp" alt=""', text)
        self.assertEqual(text.count("icon-mare"), 1)  # the empty category's tile

    def test_categoriile_goale_doar_pe_versiunea_de_laborator(self):
        def dale(laborator):
            text = self.get("/", laborator=laborator).content.decode()
            return text.split('<ul class="dale">')[1].split("</ul>")[0]

        self.assertNotIn("Studio gear", dale(laborator=False))
        self.assertEqual(dale(laborator=False).count('<li class="dala"'), 2)
        self.assertIn("Studio gear", dale(laborator=True))
        self.assertIn("0 instruments in the shop", dale(laborator=True))

    def test_marcile(self):
        pagina = self.get("/")
        self.assertEqual([b.name for b in pagina.context["branduri"]], ["Fender", "Pearl"])
        self.assertContains(pagina, f'href="/branduri/{self.fender.pk}"')
        self.assertNotContains(pagina, "Nobody")

    def test_prim_planuri_din_galerie(self):
        """"Look and listen" shows two close-ups of the instrument at the top, when its gallery has them."""
        self.assertContains(self.get("/"), "incearca-fara-poze")
        for pozitie, legenda in enumerate(("Front", "Body", "Headstock", "Back"), start=1):
            InstrumentPicture.objects.create(instrument=self.i[6], image=f"instrumente/drum-6--{pozitie}.webp",
                                             caption=legenda, position=pozitie)
        pagina = self.get("/")
        self.assertEqual([p.caption for p in pagina.context["vedeta_poze"]], ["Body", "Headstock"])
        self.assertContains(pagina, 'alt="Drum 6: Body"')
        self.assertNotContains(pagina, "incearca-fara-poze")

    def test_proiectul_doar_pe_versiunea_de_laborator(self):
        """Lab 1's description, lab 2's static image and lab 11's local time: one band, on the lab version."""
        cu, fara = self.get("/", laborator=True), self.get("/")
        for text in ("About this project", "imagini/chladni-5-8.svg", "Local time in London", 'class="ora-locala"'):
            self.assertContains(cu, text)
            self.assertNotContains(fara, text)
        for pagina in (cu, fara):  # the shop itself is the same in both
            self.assertContains(pagina, "Instruments that arrive ready to play")
            self.assertContains(pagina, "Shop by category")

    def test_un_magazin_gol(self):
        Instrument.objects.all().delete()
        cache.clear()
        for laborator in (False, True):
            with self.subTest(laborator=laborator):
                pagina = self.get("/", laborator=laborator)
                self.assertEqual(pagina.status_code, 200)
                self.assertIsNone(pagina.context["vedeta"])
                for text in ("erou-vedeta", 'id="noutati"', "Try it on the"):
                    self.assertNotContains(pagina, text)


class AntetTest(CuVitrina):
    def test_promisiunile_si_telefonul(self):
        pagina = self.get("/despre")
        for text in ("Set up in our workshop before it ships", "Free delivery in Romania",
                     f"{settings.RETURN_DAYS} days to send it back", settings.COMPANY_INFO["phone"]):
            self.assertContains(pagina, text)
        self.assertContains(pagina, 'href="tel:{}"'.format(settings.COMPANY_INFO["phone"].replace(" ", "")))

    def test_cautarea(self):
        """The box in the header is the catalogue's own name filter: its results can be narrowed there."""
        pagina = self.get("/despre")
        self.assertContains(pagina, '<form class="cautare" action="/produse" method="get" role="search">')
        self.assertContains(pagina, 'type="search" id="cautare-meniu" name="nume"')
        gasite = self.get("/produse?nume=drum")
        self.assertEqual(sorted(i.name for i in gasite.context["pagina"]), ["Drum 3", "Drum 6"])
        self.assertContains(gasite, 'name="nume" value="drum"')  # and the filters' own box shows it

    def test_scurtaturile(self):
        """Each "Find it faster" link is an address the filters understand."""
        pagina = self.get("/despre").content.decode()
        asteptate = {
            # settings.STOC_MIN or more: not the sold-out Guitar 7, nor Drum 3, the last of its kind
            "stoc=disponibil": {"Guitar 1", "Guitar 2", "Guitar 4", "Guitar 5", "Drum 6", "Guitar 8", "Guitar 9"},
            "tag=beginner": {"Guitar 2"},
            "stangaci=da": {"Guitar 4"},
            "stare=used": {"Drum 3"},
            "cu_model_3d=on": set(),
        }
        for filtru, nume in asteptate.items():
            with self.subTest(filtru=filtru):
                self.assertIn(f'href="/produse?{filtru}"', pagina)
                rezultat = self.get(f"/produse?{filtru}")
                self.assertEqual(rezultat.status_code, 200)
                self.assertNotContains(rezultat, "Some filters couldn't be used")
                self.assertEqual({i.name for i in rezultat.context["pagina"]}, nume)

    def test_atelierul_in_meniu(self):
        self.assertContains(self.get("/"), '<a href="/services">Workshop</a>', html=True)
        self.assertContains(self.get("/services"), '<a href="/services" class="activ" aria-current="true">Workshop</a>', html=True)


class PaginaInstrumentuluiTest(CuVitrina):
    def test_codul_si_reperele(self):
        pagina = self.get(f"/produse/{self.i[5].pk}")
        self.assertContains(pagina, f"Item no. RES-{self.i[5].pk:05d}")
        repere = pagina.content.decode().split('<ul class="pe-scurt">')[1].split("</ul>")[0]
        self.assertEqual(repere.count("<li>"), 3)
        for text in ("<small>Brand</small> <b>Fender</b>", "<small>Condition</small> <b>New</b>", "<small>Weight</small> <b>3.6 kg</b>"):
            self.assertIn(text, repere)
        # without a weight or a 3D finish, those two aren't asked about
        repere = self.get(f"/produse/{self.i[3].pk}").content.decode().split('<ul class="pe-scurt">')[1].split("</ul>")[0]
        self.assertEqual(repere.count("<li>"), 2)
        self.assertIn("<small>Condition</small> <b>Used</b>", repere)

    def test_producatorul(self):
        pagina = self.get(f"/produse/{self.i[5].pk}")
        self.assertContains(pagina, "USA, since 1946")
        self.assertContains(pagina, f'href="/branduri/{self.fender.pk}">Everything from Fender</a>')
        fara_an = self.get(f"/produse/{self.i[3].pk}").content.decode().split('<section class="despre-brand">')[1].split("</section>")[0]
        self.assertIn("<p>Japan</p>", fara_an)

    def test_cui_sa_ii_ceri_parerea(self):
        pagina = self.get(f"/produse/{self.i[5].pk}")
        self.assertContains(pagina, "Not sure it's the one?")
        self.assertContains(pagina, "call {}, or write to us".format(settings.COMPANY_INFO["phone"]))
        self.assertContains(pagina, '<a class="legatura-sageata" href="/contact">')

    def test_starea_si_mana(self):
        stangaci = self.get(f"/produse/{self.i[4].pk}").content.decode().split('<p class="produs-meta">')[1].split("</p>")[0]
        self.assertEqual(stangaci.count('class="eticheta-produs"'), 2)
        self.assertIn("Left-handed", stangaci)
        obisnuit = self.get(f"/produse/{self.i[5].pk}").content.decode().split('<p class="produs-meta">')[1].split("</p>")[0]
        self.assertEqual(obisnuit.count('class="eticheta-produs"'), 1)
