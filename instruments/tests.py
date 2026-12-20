"""Run with:  python manage.py test instruments"""
import re
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO

from django.test import TestCase
from django.utils import translation

from . import accesari as jurnal
from .models import Accesare


class PaginiTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group

        # Every test starts with an empty log: since lab 9 it's a table, emptied between tests
        # lab 8: /info, /log and a visit's page are for the site's administrators only (tests_permisiuni.py)
        administrator = get_user_model().objects.create_user("site", "site@example.com", "parola-lunga-123")
        administrator.groups.add(Group.objects.get(name="Administratori_site"))
        self.client.force_login(administrator)
        # the labs dictate these pages' texts in Romanian: the site's Romanian version has them word for
        # word (tests_limbi.py has the English one)
        self.client.cookies["django_language"] = "ro"

    def get(self, adresa):
        with redirect_stdout(StringIO()):  # every visit is printed to the terminal; keep tests quiet
            return self.client.get(adresa)

    def vizite(self):
        return list(Accesare.objects.order_by("id"))

    def test_toate_paginile_raspund(self):
        for adresa in ["/", "/info", "/log", "/despre", "/istoric", "/services", "/faq", "/cos_virtual"]:
            self.assertEqual(self.get(adresa).status_code, 200, adresa)

    def test_fiecare_pagina_e_inregistrata(self):
        self.get("/")
        self.get("/despre?x=1")
        self.assertEqual([a.pagina() for a in self.vizite()], ["/", "/despre"])
        self.assertEqual(self.vizite()[1].lista_parametri(), [("x", "1")])
        # lab 9: kept in the database, with who was logged in
        self.assertEqual(self.vizite()[0].utilizator.username, "site")

    def test_adminul_nu_e_inregistrat(self):
        self.get("/admin/login/")
        self.assertEqual(self.vizite(), [])

    def test_accesare_dupa_id(self):
        self.get("/")
        id_ = self.vizite()[0].id
        self.assertContains(self.get(f"/accesare{id_}"), f"Accesarea {id_}")
        self.assertEqual(self.get("/accesare999999").status_code, 404)

    def test_ultimele_mai_multe_decat_exista(self):
        self.get("/")
        raspuns = self.get("/log?ultimele=50")  # 2 visits so far: / and this one
        self.assertContains(raspuns, "Există doar 2 accesări față de 50 accesări cerute")
        self.assertEqual(len(raspuns.context["selectie"]), 2)

    def test_ultimele_care_nu_e_numar(self):
        self.assertContains(self.get("/log?ultimele=abc"), "ultimele trebuie să fie un număr natural")

    def test_exemplul_din_laborator(self):
        for _ in range(5):
            self.get("/")  # the lab's visits 1 to 5 (the database numbers them on from earlier tests)
        v = [a.id for a in self.vizite()]  # v[0] is the lab's 1, v[1] its 2 ...
        adresa = f"/log?iduri={v[1]},{v[2]}&iduri={v[4]}&iduri={v[3]},{v[1]},{v[0]}"
        fara = self.get(adresa).context["selectie"]
        cu = self.get(adresa + "&dubluri=true").context["selectie"]
        self.assertEqual([a.id for a in fara], [v[1], v[2], v[4], v[3], v[0]])
        self.assertEqual([a.id for a in cu], [v[1], v[2], v[4], v[3], v[1], v[0]])

    def test_sectiunea_parametri(self):
        raspuns = self.get("/log?iduri=1&iduri=2&tabel=tot")
        self.assertContains(raspuns, "Pagina a primit 2 parametri: iduri, tabel.")

    def test_accesari_nr(self):
        """Lab 2: how many since the server started; the table (lab 9) also has the older ones."""
        for _ in range(3):
            self.get("/")
        Accesare.objects.filter(pk=self.vizite()[0].pk).update(data=jurnal.PORNIT_LA - timedelta(hours=1))
        pagina = self.get("/log?accesari=nr")  # this visit is the fourth
        self.assertContains(pagina, "De la pornirea serverului, paginile magazinului au avut 3 accesări.")
        self.assertContains(pagina, "În baza de date, de la ultima arhivare: 4 accesări.")

    def test_accesari_detalii_e_lista_neordonata(self):
        self.assertContains(self.get("/log?accesari=detalii"), '<ul class="date-accesari">')

    def test_tabel(self):
        self.get("/")
        pagina = self.get("/log?tabel=id,pagina")
        self.assertEqual(len(pagina.context["tabel"]["antet"]), 2)
        self.assertContains(pagina, '<th scope="col">Id</th>', html=True)
        self.assertContains(pagina, '<th scope="col">Pagina</th>', html=True)
        self.assertContains(self.get("/log?tabel=nu_exista"), "Coloane necunoscute: nu_exista.")

    def test_pagini_extreme(self):
        self.get("/")
        self.get("/")
        self.get("/despre")
        (minime, _), (maxime, numar_maxim) = jurnal.pagini_extreme()
        self.assertEqual(maxime, ["/"])
        self.assertEqual(numar_maxim, 2)
        self.assertIn("/faq", minime)  # never visited, so 0


class CateTest(TestCase):
    def test_romana(self):
        with translation.override("ro"):
            self.assertEqual(jurnal.cate_accesari(1), "1 accesare")
            self.assertEqual(jurnal.cate_accesari(0), "0 accesări")
            self.assertEqual(jurnal.cate_accesari(5), "5 accesări")
            self.assertEqual(jurnal.cate_accesari(20), "20 de accesări")
            self.assertEqual(jurnal.cate_accesari(101), "101 accesări")
            self.assertEqual(jurnal.cate_accesari(100), "100 de accesări")
            self.assertEqual(jurnal.cati_parametri(1), "1 parametru")

    def test_engleza(self):
        self.assertEqual([jurnal.cate_accesari(n) for n in (0, 1, 20)], ["0 visits", "1 visit", "20 visits"])


class ModeleTest(TestCase):
    """The rules in models.py, checked both by Django (full_clean) and by PostgreSQL itself."""

    def setUp(self):
        from .models import Brand, Category, Distributor

        self.categorie = Category.objects.create(name="Basses", description="Four strings and more.")
        self.brand = Brand.objects.create(name="Fender", country="USA")
        self.distribuitor = Distributor.objects.create(name="Test Music SRL", email="test@example.com")

    def instrument(self, **campuri):
        from .models import Instrument

        valori = {
            "name": "Precision Bass", "description": "A bass.", "price": 4000,
            "category": self.categorie, "brand": self.brand, "distributor": self.distribuitor,
        }
        valori.update(campuri)
        return Instrument(**valori)

    def test_un_instrument_corect_se_salveaza(self):
        instrument = self.instrument(materials=["alder", "maple"])
        instrument.full_clean()
        instrument.save()
        self.assertEqual(instrument.condition, "new")  # the default
        self.assertEqual(instrument.materials, ["alder", "maple"])

    def test_mesajele_constrangerilor(self):
        from django.core.exceptions import ValidationError

        cazuri = [
            ({"price": 0}, "The price must be greater than 0."),
            ({"condition": "used", "stock": 3, "distributor": None}, "one of a kind"),
            ({"distributor": None}, "A new instrument needs the distributor it came from."),
            ({"weight_kg": 500}, "between 0 and 200 kg"),
        ]
        for campuri, mesaj in cazuri:
            with self.subTest(campuri=campuri):
                with self.assertRaises(ValidationError) as eroare:
                    self.instrument(**campuri).full_clean()
                self.assertIn(mesaj, str(eroare.exception))

    def test_postgresql_respinge_si_el(self):
        """Even skipping Django's checks (save() without full_clean), the database says no."""
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.instrument(price=-5).save()

    def test_mesaj_unicitate(self):
        from django.core.exceptions import ValidationError

        from .models import Category

        with self.assertRaises(ValidationError) as eroare:
            Category(name="Basses", description="Again.").full_clean()
        self.assertIn("There's already a category with this name.", str(eroare.exception))

    def test_culoare_categorie(self):
        from django.core.exceptions import ValidationError

        from .models import Category

        with self.assertRaises(ValidationError):
            Category(name="Drums", description="Kits.", color="red").full_clean()

    def test_inregistrarile_sunt_numerotate_unic_pe_instrument(self):
        from django.core.exceptions import ValidationError

        from .models import Recording

        instrument = self.instrument()
        instrument.save()
        Recording.objects.create(instrument=instrument, number=1, title="Clean", audio_file="a.wav", duration_s=5)
        with self.assertRaises(ValidationError) as eroare:
            Recording(instrument=instrument, number=1, title="Again", audio_file="b.wav", duration_s=5).full_clean()
        self.assertIn("already has a recording with this number", str(eroare.exception))


class IncarcaDateTest(TestCase):
    """python manage.py incarca_date, with uploads going to a temporary folder."""

    def setUp(self):
        import tempfile

        from django.test import override_settings

        self.dosar_media = tempfile.TemporaryDirectory()
        self.setari = override_settings(MEDIA_ROOT=self.dosar_media.name)
        self.setari.enable()

    def tearDown(self):
        self.setari.disable()
        self.dosar_media.cleanup()

    def incarca(self, *argumente):
        from django.core.management import call_command

        call_command("incarca_date", *argumente, stdout=StringIO())

    def test_incarca_tot_si_a_doua_oara_nu_dubleaza(self):
        from .models import Brand, Category, Distributor, Instrument, Recording, Service

        self.incarca()
        self.incarca()
        numere = [m.objects.count() for m in (Category, Brand, Distributor, Service, Instrument, Recording)]
        self.assertEqual(numere, [6, 9, 5, 5, 33, 9])
        strat = Instrument.objects.get(name="Fender Player II Stratocaster")
        self.assertEqual(strat.services.count(), 2)
        self.assertEqual(strat.recordings.first().audio_file.name, "inregistrari/chitara-electrica-clean.wav")

    def test_un_rand_gresit_opreste_tot(self):
        import json
        import tempfile

        from django.core.management.base import CommandError

        from .models import Category

        date = {"categories": [{"name": "Ok", "description": "Fine."}, {"name": "Bad", "description": "x", "color": "red"}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(date, f)
        with self.assertRaises(CommandError) as eroare:
            self.incarca("--fisier", f.name)
        self.assertIn("The colour must be #", str(eroare.exception))
        self.assertFalse(Category.objects.exists())  # not even the good row was kept


class CuInstrumente(TestCase):
    """Four instruments in three categories, for the tests of the listings. No tests of its own."""

    @classmethod
    def setUpTestData(cls):
        # made once for the whole class; every test still runs inside its own transaction
        from .models import Brand, Category, Distributor, Instrument

        cls.chitare = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar", display_order=2)
        cls.tobe = Category.objects.create(name="Drums", description="Kits.", icon="drum", display_order=1)
        cls.goala = Category.objects.create(name="Empty", description="For testing: no instruments.", display_order=3)
        brand = Brand.objects.create(name="Fender", country="USA")
        distribuitor = Distributor.objects.create(name="Test SRL", email="t@example.com")

        def instrument(nume, pret, categorie, taguri, stoc=5):
            return Instrument.objects.create(
                name=nume, description="x", price=pret, stock=stoc, category=categorie, brand=brand,
                distributor=distribuitor, tags=taguri,
            )

        cls.ieftin = instrument("A cheap one", 100, cls.chitare, ["beginner", "compact"], stoc=1)
        cls.scump = instrument("B dear one", 900, cls.chitare, ["stage"])
        cls.mijlociu = instrument("C middle one", 500, cls.chitare, ["beginner"])
        cls.toba = instrument("D drum", 300, cls.tobe, ["beginner", "compact"])

    def get(self, adresa):
        with redirect_stdout(StringIO()):
            return self.client.get(adresa)

    def nume(self, raspuns):
        return [i.name for i in raspuns.context["pagina"]]


class ProduseTest(CuInstrumente):
    """Lab 4: the listings, product pages, category pages and the menu."""

    def test_sortare_dupa_pret(self):
        self.assertEqual(self.nume(self.get("/produse?by=price&sort=a")), ["A cheap one", "D drum", "C middle one", "B dear one"])
        self.assertEqual(self.nume(self.get("/produse?by=price&sort=d"))[0], "B dear one")

    def test_sortare_gresita_arata_mesaj(self):
        self.assertContains(self.get("/produse?by=colour"), "not by")

    def test_cardurile(self):
        """On every page that shows instruments: the name, then right under it the tags. The brand, the
        condition and the weight are only on the instrument's own page."""
        for adresa in ("/produse", "/categorii/Guitars", f"/branduri/{self.scump.brand_id}"):
            with self.subTest(adresa=adresa):
                carduri = self.get(adresa).content.decode().split('<h2 class="card-nume">')[1:]
                self.assertTrue(carduri)
                for card in carduri:
                    self.assertRegex(card.split("</h2>", 1)[1], r'^\s*<ul class="taguri"')

    def test_partile_paginii_unui_instrument(self):
        text = self.get(f"/produse/{self.scump.pk}").content.decode()
        # the instrument, the panel it's bought from, then the description, the table and the tags
        parti = ['<div class="produs-scena">', '<section class="cumpara"', "<h2>Description</h2>", '<table class="specificatii">']
        self.assertEqual([text.count(p) for p in parti], [1, 1, 1, 1])
        self.assertEqual(sorted(parti, key=text.index), parti)
        self.assertRegex(text, r'(?s)<table class="specificatii">.*?</table>\s*<ul class="taguri"')
        panou = text.split('<section class="cumpara"')[1].split("</section>")[0]
        for bucata in ("B dear one</h1>", "Stock: <strong>", "data-cos-produs", 'class="avantaje"'):
            self.assertIn(bucata, panou)

    def test_informatiile_din_panou(self):
        """Each row leads to an answer that's on the questions page, and the warranty is the one it says there."""
        from .models import Instrument

        text = self.get(f"/produse/{self.scump.pk}").content.decode()
        panou = text.split('<section class="cumpara"')[1].split("</section>")[0]
        raspunsuri = re.findall(r'href="/faq#(\w+)"', panou)
        self.assertEqual(raspunsuri, ["livrare", "retur", "garantie", "reglaj"])
        intrebari = self.get("/faq").content.decode()
        for raspuns in raspunsuri:
            self.assertIn(f'<details id="{raspuns}">', intrebari)
        for stare, garantie in (("new", "2-year warranty"), ("used", "1-year warranty"), ("refurbished", "1-year warranty")):
            with self.subTest(stare=stare):
                Instrument.objects.filter(pk=self.scump.pk).update(condition=stare, stock=1)
                self.assertContains(self.get(f"/produse/{self.scump.pk}"), garantie)

    def test_pagina_unuia_indisponibil(self):
        from .models import Instrument

        Instrument.objects.filter(pk=self.scump.pk).update(stock=0)
        pagina = self.get(f"/produse/{self.scump.pk}")
        self.assertContains(pagina, 'class="buton-secundar-link" href="/categorii/Guitars">See similar instruments</a>')
        self.assertContains(pagina, "Anywhere in Romania")
        self.assertNotContains(pagina, "Arrives")  # nothing can be ordered
        self.assertNotContains(pagina, "data-cos-produs")

    def test_etichetele_de_pe_pagina_marcii(self):
        """That page has no filters of its own: a tag there opens the whole list, filtered by it."""
        self.assertContains(self.get(f"/branduri/{self.scump.brand_id}"), 'href="/produse?tag=stage"')

    def test_taguri_le_cer_pe_toate(self):
        self.assertEqual(sorted(self.nume(self.get("/produse?tag=beginner&tag=compact"))), ["A cheap one", "D drum"])
        self.assertEqual(self.nume(self.get("/produse?tag=stage")), ["B dear one"])

    def test_paginare_pastreaza_parametrii(self):
        with self.settings(PROD_PER_PAG=2):
            raspuns = self.get("/produse?by=price&sort=a&tag=beginner")
        self.assertContains(raspuns, "Showing instruments 1 to 2 of 3.")
        self.assertContains(raspuns, "Page 1 of 2")
        self.assertContains(raspuns, 'href="?by=price&amp;sort=a&amp;tag=beginner&amp;page=2"')

    def test_pagina_produsului_si_eroarea(self):
        raspuns = self.get(self.scump.get_absolute_url())
        self.assertContains(raspuns, "B dear one")
        self.assertContains(raspuns, "From the same category")
        asemanatoare = list(raspuns.context["asemanatoare"])
        self.assertTrue(asemanatoare)
        self.assertTrue(all(a.category == self.chitare and a != self.scump for a in asemanatoare))
        self.assertEqual(self.get("/produse/999999").status_code, 404)

    def test_stoc_limitat(self):
        # lab 10: the stock as a number
        self.assertContains(self.get(self.ieftin.get_absolute_url()), "Stock: <strong>1</strong>, only a few left", html=False)

    def test_pagina_categoriei(self):
        raspuns = self.get(self.tobe.get_absolute_url())
        self.assertEqual(self.nume(raspuns), ["D drum"])
        self.assertContains(raspuns, "Kits.")
        self.assertEqual(self.get("/categorii/Nothing").status_code, 404)

    def test_meniul_are_doar_categoriile_cu_instrumente_in_ordine(self):
        meniu = list(self.get("/").context["categorii_meniu"])
        self.assertEqual([c.name for c in meniu], ["Drums", "Guitars"])  # "Empty" is left out

    def test_actiunea_export_csv(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        User.objects.create_superuser("admin", "a@example.com", "parola")
        self.client.login(username="admin", password="parola")
        raspuns = self.client.post(
            "/admin/instruments/instrument/",
            {"action": "export_csv", "_selected_action": [self.ieftin.pk, self.toba.pk]},
        )
        self.assertEqual(raspuns["Content-Type"], "text/csv; charset=utf-8")
        text = raspuns.content.decode("utf-8-sig")
        self.assertIn("A cheap one", text)
        self.assertNotIn("B dear one", text)


class PanouFiltreTest(CuInstrumente):
    """The filter panel (several tags at once, sorting) and the menu."""

    def test_mai_multe_taguri_deodata(self):
        raspuns = self.get("/produse?tag=beginner&tag=compact")
        self.assertEqual(sorted(self.nume(raspuns)), ["A cheap one", "D drum"])

    def test_pe_pagina_categoriei_tagurile_raman_in_categorie(self):
        raspuns = self.get("/categorii/Guitars?tag=beginner")
        self.assertEqual(sorted(self.nume(raspuns)), ["A cheap one", "C middle one"])  # not the drum
        self.assertContains(raspuns, 'action="/categorii/Guitars"')

    def test_cele_mai_noi_curata_adresa(self):
        # "Newest first" sends an empty by= and a sort= that means nothing; both are dropped
        for pagina in ("/produse", "/categorii/Guitars"):
            raspuns = self.get(pagina + "?tag=beginner&by=&sort=a")
            self.assertRedirects(raspuns, pagina + "?tag=beginner", fetch_redirect_response=False)

    def taguri(self, adresa):
        context = self.get(adresa).context
        return context["taguri_filtru"]

    def test_numerele_din_panou(self):
        taguri = {tag: (numar, bifat) for tag, numar, bifat in self.taguri("/produse?tag=beginner")}
        self.assertEqual(taguri["beginner"], (3, True))  # all 3 results have it
        self.assertEqual(taguri["compact"], (2, False))  # ticking it too would leave 2
        self.assertEqual(taguri["stage"], (0, False))  # no result has it: still offered, with 0

    def test_lista_de_taguri_nu_se_schimba_cand_bifezi(self):
        inainte = [tag for tag, _, _ in self.taguri("/produse")]
        dupa = [tag for tag, _, _ in self.taguri("/produse?tag=stage")]
        self.assertEqual(inainte, dupa)  # same tags, same order

    def test_pe_pagina_categoriei_doar_tagurile_ei(self):
        taguri = [tag for tag, _, _ in self.taguri("/categorii/Drums")]
        self.assertEqual(sorted(taguri), ["beginner", "compact"])  # not "stage": no drum has it

    def test_fereastra_tagurilor(self):
        raspuns = self.get("/produse?tag=beginner")
        # every tag of the page, in the window, the ticked one ticked, and the button that opens it
        self.assertContains(raspuns, 'commandfor="alege-taguri" command="show-modal"')
        self.assertContains(raspuns, '<input type="checkbox" name="tag" value="beginner" checked autofocus>', html=True)
        self.assertContains(raspuns, '<input type="checkbox" name="tag" value="stage">', html=True)
        self.assertContains(raspuns, "Show 3 instruments")

    def test_tagurile_pentru_numarat_in_fereastra(self):
        # the instruments the window counts on: every other filter applies, the tags don't
        lista = self.get("/produse?tag=stage&pret_min=40&moneda=eur").context["taguri_instrumente"]
        self.assertEqual(len(lista), self.get("/produse?pret_min=40&moneda=eur").context["pagina"].paginator.count)
        self.assertEqual(len(self.get("/produse?tag=stage").context["taguri_instrumente"]),
                         self.get("/produse").context["pagina"].paginator.count)

    def test_mesajele_se_inchid(self):
        # every message has its own × (site.js closes it), loaded on every page
        raspuns = self.get("/produse?nume=zzz")
        text = raspuns.content.decode()
        self.assertEqual(text.count('class="mesaj-site'), text.count("data-inchide-mesaj"))
        self.assertContains(raspuns, "js/site.js")

    def test_butonul_pentru_fara_javascript(self):
        # the filters apply by themselves (filtre.js); the button stays for a browser without JavaScript
        self.assertContains(self.get("/produse"), '<button type="submit">Apply filters</button>', html=True)

    def test_ordinea_doar_cand_se_sorteaza(self):
        # newest first: ascending or descending means nothing, so the Order list is switched off
        self.assertContains(self.get("/produse"), '<select name="sort" disabled id="id_sort">', html=False)
        self.assertNotContains(self.get("/produse?by=price"), 'name="sort" disabled')

    def test_meniul(self):
        raspuns = self.get("/")
        meniu = raspuns.content.decode().split('<nav class="meniu"')[1].split("</nav>")[0]
        self.assertIn(">Products</a>", meniu)
        self.assertIn('<li class="submeniu-titlu">Categories</li>', meniu)  # lab 4's section, in the submenu
        self.assertIn("All instruments", meniu)
        self.assertIn('href="/services"', meniu)  # Setup and repairs, now under About
        self.assertEqual((meniu.count('href="/"'), meniu.count(">Home<")), (1, 0))  # the home page: only the logo


# =====================================================================================
# Lab 5
# =====================================================================================


class FiltreFormularTest(CuInstrumente):
    """Task 2: the filter form on /produse and the category pages."""

    def test_interval_de_pret(self):
        # in euro, on a page in English: they cost €19.65, €58.94, €98.23 and €176.82 (tests_monede.py has more)
        raspuns = self.get("/produse?pret_min=40&pret_max=120&moneda=eur&by=price&sort=a")
        self.assertEqual(self.nume(raspuns), ["D drum", "C middle one"])

    def test_pret_minim_peste_maxim(self):
        raspuns = self.get("/produse?pret_min=120&pret_max=40&moneda=eur")
        self.assertContains(raspuns, "The highest price can&#x27;t be lower than the lowest one.")
        self.assertContains(raspuns, "mesaj-error")  # and the error message at the top of the results
        self.assertEqual(self.nume(raspuns), ["B dear one"])  # the wrong maximum is ignored; the minimum applies

    def test_mesajele_campurilor_sunt_ale_noastre(self):
        raspuns = self.get("/produse?nume=x&pret_min=abc&moneda=eur&adaugat_de_la=2999-01-01")
        for text in ("Type at least 2 letters of the name.", "Write the price as a number, like 1500.", "No instrument was added in the future"):
            self.assertContains(raspuns, text)

    def test_filtru_dupa_cheie_straina(self):
        self.assertEqual(self.get("/produse?brand=Fender").context["pagina"].paginator.count, 4)
        self.assertContains(self.get("/produse?brand=Gibson"), "There&#x27;s no such brand in the shop.")

    def test_filtrele_modelului_3d(self):
        # the three columns the 3D models added: whether there's one, its finish, its credit
        from .models import Instrument

        Instrument.objects.filter(pk=self.ieftin.pk).update(
            model_3d="modele3d/a.glb", model_3d_variant="Ocean Blue", model_3d_credit="Ana Pop, CC BY 4.0")
        Instrument.objects.filter(pk=self.toba.pk).update(model_3d="modele3d/d.glb", model_3d_credit="Resonance")
        self.assertEqual(sorted(self.nume(self.get("/produse?cu_model_3d=on"))), ["A cheap one", "D drum"])
        self.assertEqual(self.nume(self.get("/produse?finisaj_3d=Ocean+Blue")), ["A cheap one"])
        self.assertEqual(self.nume(self.get("/produse?credit_3d=cc+by")), ["A cheap one"])
        # the finishes offered are the page's own: no drum comes in Ocean Blue
        self.assertContains(self.get("/categorii/Drums?finisaj_3d=Ocean+Blue"), "No 3D model on this page comes in Ocean Blue.")
        self.assertContains(self.get("/produse?credit_3d=..."), "Type a name or a licence, not only punctuation.")
        # they're under More filters, and its button counts them
        self.assertEqual(self.get("/produse?cu_model_3d=on&credit_3d=pop").context["numar_detalii"], 2)

    def test_fara_rezultate(self):
        self.assertContains(self.get("/produse?nume=zzz"), "No instruments match all these filters.")
        self.assertContains(self.get("/produse?nume=zzz"), "mesaj-warning")

    def test_pe_pagina_si_coloane(self):
        from django.conf import settings

        self.assertEqual(settings.PROD_PER_PAG, 12)  # the default: four rows of three
        raspuns = self.get("/produse?per_pagina=18&coloane=2")
        self.assertEqual(raspuns.context["pagina"].paginator.per_page, 18)
        self.assertContains(raspuns, 'class="grila-produse coloane-2"')
        self.assertContains(self.get("/produse?per_pagina=7"), "A page shows 6, 12, 18 or 24 instruments.")
        # with nothing in the address, the lists show the defaults the page uses; the number per
        # page is the one this visitor chose last (lab 11: kept in the cache), 18 here
        self.assertContains(self.get("/produse"), '<option value="3" selected>3</option>', html=True)
        self.assertContains(self.get("/produse"), '<option value="18" selected>18</option>', html=True)
        self.client.cookies.clear()  # another visitor: the default
        self.assertContains(self.get("/produse"), '<option value="12" selected>12</option>', html=True)

    def test_schimbarea_paginarii_avertizeaza(self):
        with self.settings(PROD_PER_PAG=2):
            raspuns = self.client.get("/produse?per_pagina=6&per_pagina_anterior=2&pagina_curenta=2", follow=True)
        self.assertRedirects(raspuns, "/produse?per_pagina=6&page=2", fetch_redirect_response=False)
        self.assertContains(raspuns, "Now showing 6 instruments per page instead of 2.")
        # on page 1 nothing is skipped, so no warning
        raspuns = self.client.get("/produse?per_pagina=12&per_pagina_anterior=6&pagina_curenta=1", follow=True)
        self.assertNotContains(raspuns, "instead of")

    def test_categoria_nu_se_poate_schimba(self):
        raspuns = self.client.get("/categorii/Drums?categorie=Guitars&tag=beginner", follow=True)
        self.assertRedirects(raspuns, "/categorii/Drums?tag=beginner")
        self.assertContains(raspuns, "The category can&#x27;t be changed on this page.")
        self.assertEqual(self.nume(raspuns), ["D drum"])
        # the page's own category, as the hidden field sends it, is fine
        raspuns = self.client.get("/categorii/Drums?categorie=Drums", follow=True)
        self.assertNotContains(raspuns, "can&#x27;t be changed")
        self.assertContains(raspuns, '<input type="hidden" name="categorie" value="Drums" readonly id="id_categorie">', html=True)

    def test_resetare(self):
        raspuns = self.client.get("/produse?tag=stage&resetat=1", follow=True)
        self.assertRedirects(raspuns, "/produse")
        self.assertContains(raspuns, "Filters cleared")
        self.assertContains(raspuns, 'id="confirma-reset"')  # the question asked before

    def test_parametrii_vechi_merg_inca(self):
        raspuns = self.get("/produse?tag=beginner&by=name&sort=d&page=1")
        self.assertEqual(self.nume(raspuns), ["D drum", "C middle one", "A cheap one"])

    def test_doar_partea_care_se_schimba(self):
        with redirect_stdout(StringIO()):
            raspuns = self.client.get("/produse?tag=stage", headers={"X-Partial": "vitrina"})
        text = raspuns.content.decode()
        self.assertTrue(text.lstrip().startswith('<div class="vitrina" id="vitrina">'))
        self.assertNotIn("<html", text)
        self.assertIn("B dear one", text)


class CuMesaje:
    """For tests of the contact form: the messages go to a temporary folder, and a valid message's data."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from . import contact

        dosar = tempfile.TemporaryDirectory()
        self.addCleanup(dosar.cleanup)
        self.dosar = Path(dosar.name)
        # the messages go to a temporary folder, not the real Mesaje_nerezolvate
        patch = mock.patch.object(contact, "DOSAR", self.dosar)
        patch.start()
        self.addCleanup(patch.stop)

    def date(self, **schimbari):
        from .forms import genereaza_cod

        date_ = {
            "nume": "Popescu",
            "prenume": "Ana-Maria",
            "cnp": "2900515123456",
            "data_nasterii": "1990-05-15",
            "email": "Ana@Example.com",
            "confirmare_email": "ana@example.com",
            "telefon": "0721 000 000",
            "tip_mesaj": "intrebare",
            "departament": "workshop",
            "subiect": "Guitar setup",
            "minim_zile_asteptare": "5",
            "mesaj": "hello.   is the   setup included?\nthanks, Popescu",
            "gdpr": "on",
            "cod_cerere": genereaza_cod(),
        }
        date_.update(schimbari)
        return date_

    def trimite(self, **schimbari):
        with redirect_stdout(StringIO()):
            return self.client.post("/contact", self.date(**schimbari))

    def erori(self, **schimbari):
        raspuns = self.trimite(**schimbari)
        self.assertEqual(raspuns.status_code, 200)
        return raspuns.context["form"].errors

    def fisiere(self, slug="workshop"):
        return sorted(p.name for p in (self.dosar / slug).glob("*.json"))


class ContactTest(CuMesaje, TestCase):
    """Task 3: the contact form, the saved JSON files and /mesaje."""

    def test_un_mesaj_bun_se_salveaza(self):
        import json

        raspuns = self.trimite()
        self.assertRedirects(raspuns, "/contact", fetch_redirect_response=False)
        [nume] = self.fisiere()
        self.assertRegex(nume, r"^mesaj_\d+\.json$")  # 5 days is more than a question's 2: not urgent
        continut = json.loads((self.dosar / "workshop" / nume).read_text(encoding="utf-8"))
        self.assertNotIn("confirmare_email", continut)
        self.assertNotIn("data_nasterii", continut)
        self.assertRegex(continut["varsta"], r"^\d+ years and \d+ months?$")
        self.assertEqual(continut["email"], "ana@example.com")
        # a capital after each sentence end, one space for many, a paragraph per line
        self.assertEqual(continut["mesaj"], "<p>hello. Is the setup included?</p><p>Thanks, Popescu</p>")
        for cheie in ("ip", "primit_la", "cod_cerere"):
            self.assertIn(cheie, continut)

    def test_urgent_cand_asteapta_cat_minimul(self):
        self.trimite(minim_zile_asteptare="2")  # a question's minimum
        [nume] = self.fisiere()
        self.assertTrue(nume.endswith("_urgent.json"))

    def test_mesajul_de_succes(self):
        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/contact", self.date(), follow=True)
        self.assertContains(raspuns, "Thank you, Popescu.")
        self.assertContains(raspuns, "mesaj-success")

    def test_validari(self):
        cazuri = [
            ({"confirmare_email": "alta@example.com"}, "confirmare_email", "The two email addresses are different."),
            ({"mesaj": "Too short. Popescu"}, "mesaj", "between 5 and 100 words"),
            ({"mesaj": "See https://example.com for the photos please Popescu"}, "mesaj", "Links aren't allowed"),
            ({"minim_zile_asteptare": "1"}, "minim_zile_asteptare", "(question), choose at least 2 days."),
            ({"tip_mesaj": "review"}, "departament", "Workshop doesn't handle reviews."),
            ({"tip_mesaj": "neselectat"}, "tip_mesaj", "Choose what kind of message this is."),
            ({"nume": "popescu"}, "nume", "Start with a capital letter."),
            ({"prenume": "Ana-maria"}, "prenume", "“maria” too"),
            ({"cnp": "2900516123456"}, "cnp", "doesn't match your date of birth"),
            ({"cnp": "29005151234"}, "cnp", "exactly 13 digits"),
            ({"data_nasterii": "2015-01-01", "cnp": ""}, "data_nasterii", "at least 18"),
            ({"email": "x@yopmail.com", "confirmare_email": "x@yopmail.com"}, "email", "Temporary email"),
            ({"subiect": "Visit shop.example.com"}, "subiect", "Words joined by dots"),
            ({"telefon": "12345"}, "telefon", "0721 000 000"),
            ({"gdpr": ""}, "gdpr", "agree that we store"),
            ({"cod_cerere": "inventat:1abc:xyz"}, "cod_cerere", "wasn't made by our site"),
        ]
        for schimbari, camp, text in cazuri:
            with self.subTest(camp=camp, text=text):
                erori = self.erori(**schimbari)
                self.assertIn(camp, erori)
                self.assertIn(text, " ".join(erori[camp]))
        self.assertFalse(self.dosar.exists() and any(self.dosar.rglob("*.json")))  # nothing was saved

    def test_codul_expirat(self):
        from unittest import mock

        from . import forms

        with mock.patch.object(forms, "COD_VALABIL", timedelta(seconds=-1)):
            erori = self.erori()
        self.assertIn("opened too long ago", " ".join(erori["cod_cerere"]))

    def test_mesaje_doar_pentru_personal(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        self.trimite(minim_zile_asteptare="2")
        self.assertEqual(self.client.get("/mesaje").status_code, 302)  # to the admin's login page
        from django.contrib.auth.models import Group

        # lab 8: adding needs the permission, which the group Administratori_produse has
        personal = User.objects.create_user("personal", password="parola")
        personal.groups.add(Group.objects.get(name="Administratori_produse"))
        self.client.login(username="personal", password="parola")
        from django.utils import timezone

        azi = timezone.localdate()
        with redirect_stdout(StringIO()):
            raspuns = self.client.get(f"/mesaje/workshop/{azi.year}/{azi.month}")
            self.assertContains(raspuns, "Guitar setup")
            self.assertContains(raspuns, "eticheta-urgent")
            self.assertContains(raspuns, "<p>hello. Is the setup included?</p>", html=False)
            self.assertContains(self.client.get(f"/mesaje/workshop/{azi.year - 1}"), "No messages for Workshop")
            self.assertEqual(self.client.get(f"/mesaje/workshop/{azi.year}/13").status_code, 404)
            self.assertEqual(self.client.get(f"/mesaje/nowhere/{azi.year}").status_code, 404)
            self.assertContains(self.client.get("/mesaje"), "Quality assurance")


class DinContTest(CuMesaje, TestCase):
    """What the site already knows is filled in from the account and locked, with a pencil that
    changes it on the account (forms.din_cont); and the signature the message's label asks for."""

    def setUp(self):
        super().setUp()
        from .models import Profile, User

        self.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana-Maria",
                                            last_name="Popescu", phone="0721 000 000")
        Profile.objects.create(user=self.ana, date_of_birth="1990-05-15")
        self.client.force_login(self.ana)

    def test_contactul_ia_ce_stie_contul(self):
        pagina = self.client.get("/contact")
        form = pagina.context["form"]
        for camp in ("nume", "prenume", "email", "confirmare_email", "telefon", "data_nasterii"):
            with self.subTest(camp=camp):
                self.assertTrue(form.fields[camp].disabled)
        html = pagina.content.decode()
        self.assertIn('value="Popescu" maxlength="10" required disabled id="id_nume"', html)
        # the pencil: "Your details" at that field, and back here after saving
        self.assertIn('href="/profil/date?next=/contact#id_last_name"', html)
        self.assertIn('href="/profil/date?next=/contact#id_date_of_birth"', html)
        self.assertNotIn('disabled id="id_cnp"', html)  # the account has no CNP: typed here

    def test_ce_e_blocat_nu_se_poate_schimba(self):
        import json

        # what comes back for a locked field is ignored: the account's values are used
        raspuns = self.trimite(nume="Ionescu", email="altul@example.com", confirmare_email="altul@example.com")
        self.assertRedirects(raspuns, "/contact", fetch_redirect_response=False)
        [nume] = self.fisiere()
        continut = json.loads((self.dosar / "workshop" / nume).read_text(encoding="utf-8"))
        self.assertEqual((continut["nume"], continut["email"]), ("Popescu", "ana@example.com"))

    def test_o_valoare_gresita_ramane_de_scris(self):
        # a family name too long for the contact form (10 characters): filled in, but open
        self.ana.last_name = "Popescu-Ionescu"
        self.ana.save()
        form = self.client.get("/contact").context["form"]
        self.assertFalse(form.fields["nume"].disabled)
        self.assertEqual(form["nume"].value(), "Popescu-Ionescu")

    def test_semnatura(self):
        erori = self.erori(mesaj="Is the setup included in the price? Thanks")
        self.assertIn("Sign your message: end it with your family name, Popescu.", erori["mesaj"])
        # in any case, and with what follows the last word
        raspuns = self.trimite(mesaj="Is the setup included in the price? Thanks, popescu!")
        self.assertRedirects(raspuns, "/contact", fetch_redirect_response=False)
        self.assertContains(self.client.get("/contact"), "Your message, signed with your family name at the end")

    def test_creionul_duce_inapoi(self):
        date_ = {"username": "ana", "first_name": "Ana-Maria", "last_name": "Pop", "email": "ana@example.com",
                 "phone": "0721 000 000", "country": "Romania", "county": "", "city": "", "street": "",
                 "date_of_birth": "1990-05-15", "level": "", "favorite_category": "", "next": "/contact"}
        self.assertRedirects(self.client.post("/profil/date", date_), "/contact", fetch_redirect_response=False)
        self.assertContains(self.client.get("/contact"), 'value="Pop" maxlength="10" required disabled')
        # only an address of this site
        date_["next"] = "https://elsewhere.example/"
        self.assertRedirects(self.client.post("/profil/date", date_), "/profil", fetch_redirect_response=False)
        self.assertContains(self.client.get("/profil/date?next=/cos/comanda"), 'name="next" value="/cos/comanda"')

    def test_urmarirea_ia_emailul_contului(self):
        form = self.client.get("/urmarire").context["form"]
        self.assertTrue(form.fields["email"].disabled)
        self.assertEqual(form["email"].value(), "ana@example.com")


class InstrumentFormTest(CuInstrumente):
    """Task 4: adding an instrument with a ModelForm."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        from django.contrib.auth.models import Group

        # lab 8: adding needs the permission, which the group Administratori_produse has
        personal = User.objects.create_user("personal", password="parola")
        personal.groups.add(Group.objects.get(name="Administratori_produse"))
        self.client.login(username="personal", password="parola")

    def date(self, **schimbari):
        date_ = {
            "name": "Telecaster Thinline", "description": "A semi-hollow Telecaster.",
            "category": self.chitare.pk, "brand": self.ieftin.brand.pk, "condition": "new",
            "distributor": self.ieftin.distributor.pk, "stock": "4", "tags": "Vintage, beginner, vintage",
            "pret_achizitie": "500", "adaos": "30",
        }
        date_.update(schimbari)
        return date_

    def trimite(self, **schimbari):
        with redirect_stdout(StringIO()):
            return self.client.post("/produse/adauga", self.date(**schimbari))

    def test_pretul_se_calculeaza(self):
        from .models import Instrument

        raspuns = self.trimite()
        instrument = Instrument.objects.get(name="Telecaster Thinline")
        self.assertRedirects(raspuns, instrument.get_absolute_url(), fetch_redirect_response=False)
        # typed in euro, on a page in English: 500 × 5.09 = 2545 lei, + 30% = 3308.50, ending in 9
        self.assertEqual(instrument.price, 3309)
        self.assertEqual(instrument.tags, ["vintage", "beginner"])  # the model's clean() ran too

    def test_pretul_in_lei_pe_pagina_in_romana(self):
        from .models import Instrument

        self.client.cookies["django_language"] = "ro"
        self.assertContains(self.get("/produse/adauga"), "Preț de achiziție (lei)")
        self.trimite(pret_achizitie="3500")
        self.assertEqual(Instrument.objects.get(name="Telecaster Thinline").price, 4559)  # 3500 + 30% = 4550, ending in 9

    def test_validari(self):
        cazuri = [
            ({"name": "TELECASTER"}, "name", "all in capitals"),
            ({"name": "See www.fender.com"}, "name", "Words joined by dots"),
            ({"description": "Details at https://fender.com"}, "description", "Links aren't allowed"),
            ({"pret_achizitie": "1"}, "pret_achizitie", "between €2 and €20,000"),
            ({"adaos": "200"}, "adaos", "between 5% and 150%"),
            ({"stock": "500"}, "stock", "more than 200"),
            ({"condition": "used", "adaos": "80"}, "adaos", "60% at most"),
            ({"tags": "ok, " + "x" * 31}, "tags", "Tag 2: a tag fits in 30 characters."),
        ]
        for schimbari, camp, text in cazuri:
            with self.subTest(camp=camp, text=text):
                raspuns = self.trimite(**schimbari)
                self.assertEqual(raspuns.status_code, 200)
                self.assertIn(text, " ".join(raspuns.context["form"].errors[camp]))

    def test_doar_pentru_personal(self):
        # lab 8: without the permission, the 403 page with the lab's title (tests_permisiuni.py has more)
        self.client.logout()
        self.client.cookies["django_language"] = "ro"
        self.assertContains(self.client.get("/produse/adauga"), "Eroare adaugare produse", status_code=403)


# =====================================================================================
# Lab 6
# =====================================================================================


class ConturiTest(TestCase):
    """Signing up, logging in and out, the profile from the session, changing details and password."""

    PAROLA = "acorduri-de-chitara-7"

    def date(self, **schimbari):
        date_ = {
            "username": "ana", "first_name": "Ana", "last_name": "Popescu", "email": "Ana@Example.com",
            "phone": "0721 000 000", "country": "Romania", "county": "Iasi", "city": "Iași",
            "street": "Strada Lăpușneanu 12", "password1": self.PAROLA, "password2": self.PAROLA,
            "date_of_birth": "", "level": "", "favorite_category": "",
        }
        date_.update(schimbari)
        return date_

    def inregistreaza(self, **schimbari):
        """Signs up, and (lab 7) confirms the email straight in the database, so the tests below can log
        in with the form. The link itself, and what happens before it's opened: tests_confirmare.py."""
        from .models import User

        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/inregistrare", self.date(**schimbari))
        User.objects.filter(username=schimbari.get("username", "ana")).update(email_confirmat=True)
        return raspuns

    def logheaza(self, pastreaza=False, **extra):
        date_ = {"username": "ana", "password": self.PAROLA, **extra}
        if pastreaza:
            date_["pastreaza"] = "on"
        with redirect_stdout(StringIO()):
            return self.client.post("/login", date_)

    def test_fara_profil_nu_se_creeaza_rand(self):
        from .models import Profile, User

        raspuns = self.inregistreaza()
        self.assertRedirects(raspuns, "/inregistrare/trimis", fetch_redirect_response=False)  # "check your email"
        ana = User.objects.get(username="ana")
        self.assertEqual(ana.email, "ana@example.com")
        self.assertEqual(ana.county, "Iași")  # spelled properly
        self.assertNotEqual(ana.password, self.PAROLA)  # stored hashed
        self.assertTrue(ana.check_password(self.PAROLA))
        self.assertFalse(Profile.objects.exists())

    def test_cu_profil_se_creeaza_rand(self):
        from .models import Profile

        self.inregistreaza(level="intermediate", date_of_birth="1999-05-20")
        profil = Profile.objects.get()
        self.assertEqual((profil.user.username, profil.level, str(profil.date_of_birth)), ("ana", "intermediate", "1999-05-20"))

    def test_validari(self):
        from .models import User

        User.objects.create_user("alta", "alta@example.com", "parola-lunga-123", phone="0700 000 000")
        cazuri = [
            ({"phone": "12345"}, "phone", "0721 000 000"),
            ({"county": "Atlantis"}, "county", "isn't a Romanian county"),
            ({"county": "Bavaria", "country": "Germany"}, None, None),  # outside Romania, any region
            ({"city": "iasi"}, "city", "Start with a capital letter."),
            ({"street": "Strada Lăpușneanu"}, "street", "Add the number too"),
            ({"country": "Romania2"}, "country", "only letters"),
            ({"password2": "alta-parola-123"}, "password2", "The two passwords are different."),
            ({"email": "ALTA@example.com"}, "email", "There's already an account with this email."),
            ({"first_name": ""}, None, None),  # the name is optional: checkout asks for it
            ({"city": ""}, "city", "Type the town or city too, or leave the address empty."),
            ({"date_of_birth": "2999-01-01"}, "date_of_birth", "in the future"),
            # the country is optional too, but an address needs one
            ({"country": ""}, "country", "Type the country too, or leave the address empty."),
            ({"country": "", "street": "", "city": "", "county": ""}, None, None),
        ]
        for schimbari, camp, text in cazuri:
            with self.subTest(schimbari=schimbari):
                raspuns = self.inregistreaza(**schimbari)
                if camp is None:
                    self.assertEqual(raspuns.status_code, 302)
                    User.objects.filter(username="ana").delete()
                    continue
                self.assertEqual(raspuns.status_code, 200)
                self.assertIn(text, " ".join(raspuns.context["form"].errors[camp]))
                self.assertContains(raspuns, "mesaj-error")

    def test_doar_cele_patru_campuri(self):
        """A username, an email and the password twice are enough; the rest waits for checkout."""
        from .models import Profile, User

        pagina = self.client.get("/inregistrare")
        self.assertContains(pagina, '<details class="mai-mult-acum">')  # folded, every field still in the form
        for camp in ("first_name", "phone", "street", "county", "country", "level", "date_of_birth"):
            self.assertContains(pagina, f'name="{camp}"')
        self.assertNotContains(pagina, 'name="bio"')  # "About you" is gone: nothing needed it
        # only the account's four boxes are required; the country is optional like the rest
        self.assertEqual(pagina.content.decode().count("camp-obligatoriu"), 4)
        raspuns = self.inregistreaza(first_name="", last_name="", phone="", county="", city="", street="")
        self.assertRedirects(raspuns, "/inregistrare/trimis", fetch_redirect_response=False)
        ana = User.objects.get(username="ana")
        self.assertEqual((ana.phone, ana.street, ana.addresses.count()), ("", "", 0))
        self.assertFalse(Profile.objects.filter(user=ana).exists())

    def test_sectiunea_se_deschide_cand_are_ceva(self):
        # a wrong phone, or anything typed in it: it comes back open, so nothing is hidden
        self.assertContains(self.inregistreaza(phone="123"), '<details class="mai-mult-acum" open>')
        self.assertContains(self.inregistreaza(password2="alta", level="beginner"), '<details class="mai-mult-acum" open>')
        self.assertContains(self.inregistreaza(password2="alta", first_name="", last_name="", phone="", county="",
                                               city="", street=""), '<details class="mai-mult-acum">')

    def test_pastrat_logat_o_zi(self):
        self.inregistreaza()
        raspuns = self.logheaza(pastreaza=True)
        self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.session.get_expiry_age(), 24 * 60 * 60)

    def test_nepastrat_pana_la_inchiderea_browserului(self):
        self.inregistreaza()
        self.logheaza()
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.assertContains(self.client.get("/profil"), "until you close the browser")

    def test_parola_gresita(self):
        self.inregistreaza()
        raspuns = self.logheaza(password="gresit")
        self.assertContains(raspuns, "Wrong username or password.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_profilul_vine_din_sesiune(self):
        from .models import User

        self.inregistreaza(level="advanced")
        self.logheaza()
        self.assertEqual(self.client.session["cont"]["utilizator"]["first_name"], "Ana")
        raspuns = self.client.get("/profil")
        self.assertContains(raspuns, "Hello, Ana")
        self.assertContains(raspuns, "Advanced")
        # changed behind the session's back: the page still shows the session's copy
        User.objects.filter(username="ana").update(first_name="Ioana")
        self.assertContains(self.client.get("/profil"), "Hello, Ana")

    def test_profil_doar_logat(self):
        self.assertRedirects(self.client.get("/profil"), "/login?next=/profil", fetch_redirect_response=False)

    def test_next_doar_spre_site(self):
        self.inregistreaza()
        self.assertRedirects(self.logheaza(next="/produse"), "/produse", fetch_redirect_response=False)
        self.client.post("/logout")
        self.assertRedirects(self.logheaza(next="https://altundeva.example/"), "/profil", fetch_redirect_response=False)

    def test_logout_apare_doar_logat_si_cere_post(self):
        self.inregistreaza()
        anonim = self.client.get("/").content.decode()
        self.assertIn("Log in", anonim)
        self.assertNotIn("Log out", anonim)
        self.logheaza()
        self.assertContains(self.client.get("/"), "Log out")
        self.assertEqual(self.client.get("/logout").status_code, 405)  # a link can't log you out
        raspuns = self.client.post("/logout", follow=True)
        self.assertContains(raspuns, "You&#x27;re logged out.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_date_adauga_actualizeaza_si_sterge_profilul(self):
        from .models import Profile

        self.inregistreaza()
        self.logheaza()
        campuri = {k: v for k, v in self.date().items() if not k.startswith("password")}
        with redirect_stdout(StringIO()):
            raspuns = self.client.post("/profil/date", {**campuri, "level": "beginner"})
            self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
            self.assertEqual(Profile.objects.get().level, "beginner")  # added
            self.client.post("/profil/date", {**campuri, "level": "professional", "first_name": "Anca", "city": "Cluj-Napoca"})
            self.assertEqual(Profile.objects.get().level, "professional")  # updated
            pagina = self.client.get("/profil")
            self.assertContains(pagina, "Anca")  # the session was updated too
            self.assertContains(pagina, "Professional")
            # the address isn't part of this form any more (the saved addresses are): it's left as it was
            from .models import User

            self.assertEqual(User.objects.get(username="ana").city, "Iași")
            self.client.post("/profil/date", campuri)
            self.assertFalse(Profile.objects.exists())  # emptied: no row

    def test_schimbarea_parolei(self):
        self.inregistreaza()
        self.logheaza()
        nou = "alta-parola-pentru-ana-9"
        with redirect_stdout(StringIO()):
            gresit = self.client.post("/profil/parola", {"old_password": "nu", "new_password1": nou, "new_password2": nou})
            self.assertIn("That isn't your current password.", " ".join(gresit.context["form"].errors["old_password"]))
            raspuns = self.client.post("/profil/parola", {"old_password": self.PAROLA, "new_password1": nou, "new_password2": nou})
            self.assertRedirects(raspuns, "/profil", fetch_redirect_response=False)
            self.assertEqual(self.client.get("/profil").status_code, 200)  # still logged in here
        self.client.post("/logout")
        self.assertRedirects(self.logheaza(password=nou), "/profil", fetch_redirect_response=False)


class ModeleUtilizatoriTest(TestCase):
    """The rules of the new tables."""

    @classmethod
    def setUpTestData(cls):
        from .models import Brand, Category, Department, Employee, Instrument, User

        cls.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123")
        cls.ion = User.objects.create_user("ion", "ion@example.com", "parola-lunga-123")
        cls.atelier = Department.objects.get(slug="workshop")
        cls.angajat = Employee.objects.create(user=cls.ion, department=cls.atelier, job_title="Luthier", salary=6000)
        categorie = Category.objects.create(name="Guitars", color="#2D6B5D")
        brand = Brand.objects.create(name="Fender", country="USA")
        cls.chitara = Instrument.objects.create(name="Strat", price=4000, stock=1, condition="used", category=categorie, brand=brand)

    def test_seful_lucreaza_in_departament(self):
        from django.core.exceptions import ValidationError

        from .models import Department

        self.atelier.head = self.angajat
        self.atelier.full_clean()  # works there: fine
        comenzi = Department.objects.get(slug="orders")
        comenzi.head = self.angajat
        with self.assertRaisesMessage(ValidationError, "works in Workshop, not in this department"):
            comenzi.full_clean()

    def test_comanda_cu_produse_si_cantitati(self):
        from .models import Order, OrderItem

        comanda = Order.objects.create(user=self.ana, email=self.ana.email, payment_method="card", by_courier=False)
        OrderItem.objects.create(order=comanda, instrument=self.chitara, quantity=2, unit_price=4000)
        self.assertEqual(list(comanda.products.all()), [self.chitara])  # the many-to-many through OrderItem
        self.assertEqual(comanda.total(), 8000)

    def test_reguli_in_baza_de_date(self):
        from django.db import IntegrityError, transaction

        from .models import Order, Question, Review

        cazuri = [
            lambda: Order.objects.create(user=self.ana, email="a@example.com", payment_method="cash_on_delivery", by_courier=False),
            lambda: Order.objects.create(user=None, email="", by_courier=False),  # every order has an email
            lambda: Order.objects.create(email="a@example.com", by_courier=True, delivery_address=""),  # a courier needs an address
            lambda: Review.objects.create(user=self.ana, instrument=self.chitara, rating=6),
            lambda: Question.objects.create(user=self.ana, instrument=self.chitara, text="Weight?", answer="3.6 kg"),
        ]
        for caz in cazuri:
            with self.subTest(), self.assertRaises(IntegrityError), transaction.atomic():
                caz()
