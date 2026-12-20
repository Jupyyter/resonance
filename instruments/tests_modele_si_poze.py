"""The sample 3D models and pictures (manage.py modele_si_poze) and the model's finish field.
Run with the others:  python manage.py test instruments

The copies go to a temporary folder (override_settings(MEDIA_ROOT=...)), never to media/.
"""
import re
import shutil
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings

from .management.commands.modele_si_poze import CREDIT
from .models import Brand, Category, Instrument, InstrumentPicture
from .validatori import finisaje_glb

DOSAR_MEDIA = tempfile.mkdtemp()
MODELE = Path(settings.BASE_DIR) / "date_exemplu" / "modele3d"


@override_settings(MEDIA_ROOT=DOSAR_MEDIA)
class ModeleSiPozeTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(name="Fender", country="USA")
        cls.categorii = {
            nume: Category.objects.create(name=nume, description="x", icon="guitar")
            for nume in ["Electric guitars", "Acoustic guitars", "Basses", "Keyboards and synthesizers",
                         "Drums and percussion", "Studio and live gear"]
        }

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DOSAR_MEDIA, ignore_errors=True)

    def instrument(self, nume, categorie, **campuri):
        # "used": a new instrument would also need a distributor (a rule from Lab 6)
        return Instrument.objects.create(
            name=nume, description=campuri.pop("description", "Plays."), price=1000, condition="used",
            category=self.categorii[categorie], brand=self.brand, **campuri,
        )

    def ruleaza(self, *argumente):
        iesire = StringIO()
        call_command("modele_si_poze", *argumente, stdout=iesire)
        return iesire.getvalue()

    def pagina(self, instrument):
        """The instrument's page, as text. The visit log prints each visit; the tests don't need to see it."""
        with redirect_stdout(StringIO()):
            return self.client.get(instrument.get_absolute_url()).content.decode()

    # ---------- which model, which finish ----------

    def test_alege_modelul_si_finisajul(self):
        cazuri = [
            # name, category, extra fields: model file, finish, picture
            ("Fender Player Mustang, Ocean Blue", "Electric guitars", {},
             "chitara-electrica", "Ocean Blue", "chitara-electrica-ocean-blue.webp"),
            ("Gibson Les Paul Studio, Vintage White", "Electric guitars", {},
             "chitara-electrica-singlecut", "Vintage White", "chitara-electrica-singlecut-vintage-white.webp"),
            # no finish in the name: the description's "Cherry finish" counts
            ("Gibson SG Standard", "Electric guitars", {"description": "Cherry finish with light play wear."},
             "chitara-electrica-sg", "Cherry", "chitara-electrica-sg-cherry.webp"),
            ("Fender Player II Telecaster, Butterscotch Blonde", "Electric guitars", {},
             "chitara-electrica-t", "Butterscotch", "chitara-electrica-t-butterscotch.webp"),
            # left-handed, and this shape has no mirrored file: the right-handed one
            ("Fender Player II Telecaster LH, Black", "Electric guitars", {"left_handed": True},
             "chitara-electrica-t", "Black", "chitara-electrica-t-black.webp"),
            ("Yamaha C40 II", "Acoustic guitars", {}, "chitara-clasica", "Natural", "chitara-clasica-natural.webp"),
            ("Ibanez SR300E, Candy Apple Red", "Basses", {},
             "chitara-bas-modern", "Candy Apple Red", "chitara-bas-modern-candy-apple-red.webp"),
            ("Fender Player II Jazz Bass, Sea Foam Green", "Basses", {"left_handed": True},
             "chitara-bas-stangaci", "Sea Foam Green", "chitara-bas-stangaci-sea-foam-green.webp"),
            ("Yamaha FS800, Sunburst", "Acoustic guitars", {},
             "chitara-acustica", "Sunburst", "chitara-acustica-sunburst.webp"),
            ("Yamaha P-225, Black", "Keyboards and synthesizers", {}, "pian-digital", "Black", "pian-digital-black.webp"),
            ("Roland JD-Xi, Candy Apple Red", "Keyboards and synthesizers", {},
             "sintetizator", "Candy Apple Red", "sintetizator-candy-apple-red.webp"),
            ("Zildjian S Series 20in Ride", "Drums and percussion", {}, "cinel", "", "cinel.webp"),
            ("Zildjian A New Beat 14in Hi-Hats", "Drums and percussion", {}, "hi-hat", "", "hi-hat.webp"),
            ("Roland SPD-SX PRO", "Drums and percussion", {}, "pad", "", "pad.webp"),
            ("Roland TD-17KVX2", "Drums and percussion", {}, "set-tobe-electronice", "", "set-tobe-electronice.webp"),
        ]
        for nume, categorie, campuri, *_ in cazuri:
            self.instrument(nume, categorie, **campuri)
        self.ruleaza()
        for nume, _, _, model, finisaj, poza in cazuri:
            with self.subTest(nume):
                i = Instrument.objects.get(name=nume)
                self.assertEqual(i.model_3d.name, f"exemplu/modele3d/{model}.glb")
                self.assertEqual(i.model_3d_variant, finisaj)
                self.assertEqual(i.model_3d_credit, CREDIT)
                self.assertEqual(i.image.name, f"exemplu/poze/{poza}")
                self.assertTrue(Path(i.image.path).exists())

    def test_tobele_primesc_un_finisaj_al_lor(self):
        # "Rydeen" isn't a ride cymbal; with no finish in the text, the kit gets one picked by name
        kit = self.instrument("Yamaha Rydeen five-piece kit", "Drums and percussion")
        toba = self.instrument("Pearl Sensitone snare", "Drums and percussion")
        self.ruleaza()
        kit.refresh_from_db()
        toba.refresh_from_db()
        self.assertEqual(kit.model_3d.name, "exemplu/modele3d/set-tobe.glb")
        self.assertIn(kit.model_3d_variant, finisaje_glb(MODELE / "set-tobe.glb"))
        self.assertEqual(toba.model_3d.name, "exemplu/modele3d/toba-mica.glb")
        self.assertIn(toba.model_3d_variant, finisaje_glb(MODELE / "toba-mica.glb"))
        # the same name always gets the same one
        ales = kit.model_3d_variant
        self.ruleaza()
        kit.refresh_from_db()
        self.assertEqual(kit.model_3d_variant, ales)

    def test_finisaj_pe_care_modelul_nu_il_are(self):
        i = self.instrument("Fender Stratocaster, Purple Haze", "Electric guitars")
        self.ruleaza()
        i.refresh_from_db()
        self.assertEqual(i.model_3d_variant, finisaje_glb(MODELE / "chitara-electrica.glb")[0])

    def test_categorie_fara_regula(self):
        i = self.instrument("Shure SM58", "Studio and live gear")
        iesire = self.ruleaza()
        i.refresh_from_db()
        self.assertFalse(i.model_3d)
        self.assertIn("No sample model for Shure SM58 (Studio and live gear)", iesire)

    # ---------- the gallery: the other views of the same model, in the same finish ----------

    def test_galeria(self):
        chitara = self.instrument("Gibson SG Standard", "Electric guitars", description="Cherry finish with light play wear.")
        cinel = self.instrument("Zildjian S Series 20in Ride", "Drums and percussion")
        iesire = self.ruleaza()
        poze = list(chitara.pictures.all())
        self.assertEqual([p.image.name for p in poze], [
            f"exemplu/poze/chitara-electrica-sg-cherry--{vedere}.webp" for vedere in ("fata", "corp", "cap", "spate")])
        self.assertEqual([(p.caption, p.caption_ro, p.position) for p in poze],
                         [("Front", "Față", 1), ("Body", "Corp", 2), ("Headstock", "Cap", 3), ("Back", "Spate", 4)])
        self.assertTrue(all(Path(p.image.path).exists() for p in poze))
        self.assertIn(f"Gallery pictures: {InstrumentPicture.objects.count()}.", iesire)
        self.assertGreaterEqual(cinel.pictures.count(), 1)  # a cymbal has fewer views than a guitar
        self.assertLess(cinel.pictures.count(), 4)
        # a second run puts the same ones back: no instrument ends up with its views twice
        inainte = list(InstrumentPicture.objects.values_list("instrument", "image", "caption", "position"))
        self.ruleaza()
        self.assertEqual(list(InstrumentPicture.objects.values_list("instrument", "image", "caption", "position")), inainte)

    def test_galeria_ta_ramane(self):
        """A picture uploaded in the admin isn't a sample: it's kept, by the command and by --scoate."""
        chitara = self.instrument("Gibson SG Standard", "Electric guitars")
        a_mea = InstrumentPicture(instrument=chitara, caption="On stage", position=9)
        a_mea.image.save("pe-scena.png", SimpleUploadedFile("pe-scena.png", b"\x89PNG"))
        self.ruleaza()
        self.assertEqual(chitara.pictures.count(), 5)
        self.assertEqual(chitara.pictures.last().caption, "On stage")
        self.ruleaza("--scoate")
        self.assertEqual([p.caption for p in chitara.pictures.all()], ["On stage"])

    def test_pagina_arata_galeria(self):
        chitara = self.instrument("Gibson SG Standard", "Electric guitars")
        self.ruleaza()
        for limba, legenda in (("en", "Headstock"), ("ro", "Cap")):
            with self.subTest(limba=limba):
                self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = limba
                pagina = self.pagina(chitara)
                # the model, the picture, then the four views: six thumbnails, and what each one shows
                self.assertEqual(re.findall(r'<input type="radio" name="vedere" value="([\w-]+)"', pagina),
                                 ["model", "foto", "poza-1", "poza-2", "poza-3", "poza-4"])
                self.assertEqual(re.findall(r'data-vedere="([\w-]+)"', pagina), ["foto", "poza-1", "poza-2", "poza-3", "poza-4"])
                self.assertIn('value="model" checked', pagina)  # the model is what the page opens with
                self.assertIn(f'alt="Gibson SG Standard: {legenda}"', pagina)
                self.assertIn(f'alt="{legenda}" width="80" height="80"', pagina)
        self.client.cookies.clear()

    def test_fara_model_si_fara_galerie_nu_e_nimic_de_ales(self):
        i = self.instrument("Shure SM58", "Studio and live gear")
        pagina = self.pagina(i)
        self.assertNotIn("comutator-vedere", pagina)
        self.assertEqual(pagina.count('class="foto-produs"'), 1)  # the "no picture yet" image

    # ---------- your own files stay yours ----------

    def test_nu_atinge_ce_ai_incarcat_tu(self):
        i = self.instrument("Fender Player Mustang, Ocean Blue", "Electric guitars", model_3d_credit="Ana Pop, CC BY 4.0")
        i.model_3d.save("al-meu.glb", SimpleUploadedFile("al-meu.glb", (MODELE / "cinel.glb").read_bytes()))
        i.image.save("poza-mea.png", SimpleUploadedFile("poza-mea.png", b"\x89PNG"))
        model, poza = i.model_3d.name, i.image.name
        iesire = self.ruleaza()
        i.refresh_from_db()
        self.assertEqual((i.model_3d.name, i.image.name, i.model_3d_credit), (model, poza, "Ana Pop, CC BY 4.0"))
        self.assertIn("Kept 1 3D model(s) of your own.", iesire)

    def test_modelele_vechi_sunt_inlocuite(self):
        # what incarca_date used to give: a stand-in in modele3d/, with the stand-in credit
        i = self.instrument("Fender Player Mustang, Ocean Blue", "Electric guitars", model_3d_credit=CREDIT)
        i.model_3d.name = "modele3d/chitara-electrica.glb"
        i.save()
        self.ruleaza()
        i.refresh_from_db()
        self.assertEqual(i.model_3d.name, "exemplu/modele3d/chitara-electrica.glb")
        self.assertEqual(i.model_3d_variant, "Ocean Blue")

    def test_a_doua_rulare_refoloseste_copiile(self):
        self.instrument("Fender Player Mustang, Ocean Blue", "Electric guitars")
        self.instrument("Fender Jazzmaster, Ocean Blue", "Electric guitars")
        self.ruleaza()
        copie = Path(DOSAR_MEDIA) / "exemplu" / "modele3d" / "chitara-electrica.glb"
        copie.write_bytes(b"an old version")  # as if the sample had been remade since
        self.ruleaza()
        self.assertEqual(copie.read_bytes(), (MODELE / "chitara-electrica.glb").read_bytes())
        # one copy for both guitars, and no second one with a random ending
        self.assertEqual(sorted(p.name for p in copie.parent.glob("chitara-electrica*")), ["chitara-electrica.glb"])

    def test_scoate(self):
        al_meu = self.instrument("Fender Player Mustang, Ocean Blue", "Electric guitars", model_3d_credit="Ana Pop")
        al_meu.model_3d.save("al-meu.glb", SimpleUploadedFile("al-meu.glb", (MODELE / "cinel.glb").read_bytes()))
        mostra = self.instrument("Roland SPD-SX PRO", "Drums and percussion")
        self.ruleaza()
        iesire = self.ruleaza("--scoate")
        al_meu.refresh_from_db()
        mostra.refresh_from_db()
        self.assertFalse(mostra.model_3d)
        self.assertFalse(mostra.image)
        self.assertEqual(mostra.model_3d_credit, "")
        self.assertTrue(al_meu.model_3d)  # its own model stays; its picture was a sample
        self.assertFalse(al_meu.image)
        self.assertIn("Took away 1 sample 3D model(s) and 2 sample picture(s).", iesire)

    # ---------- the finish on the product page, and its check ----------

    def test_pagina_arata_finisajul(self):
        i = self.instrument("Fender Player Mustang, Ocean Blue", "Electric guitars")
        self.ruleaza()
        pagina = self.pagina(i)
        self.assertIn('variant-name="Ocean Blue"', pagina)
        self.assertIn('src="/media/exemplu/poze/chitara-electrica-ocean-blue.webp"', pagina)  # the "Picture" choice
        self.assertIn('<input type="radio" name="vedere" value="foto"><img src="/media/exemplu/poze/chitara-electrica-ocean-blue.webp" alt="Picture"', pagina)
        self.assertIn("<small>Finish</small>", pagina)  # and among the facts under the stage

    def test_finisajul_trebuie_sa_existe_in_model(self):
        i = Instrument(name="X", description="x", price=1, condition="used",
                       category=self.categorii["Basses"], brand=self.brand, model_3d_variant="Purple Haze")
        with self.assertRaisesMessage(ValidationError, "Upload a 3D model first"):
            i.full_clean()
        i.model_3d = SimpleUploadedFile("bas.glb", (MODELE / "chitara-bas.glb").read_bytes())
        with self.assertRaisesMessage(ValidationError, "This model's finishes are: Sunburst, Black, Olympic White"):
            i.full_clean()
        i.model_3d_variant = "Sea Foam Green"
        i.full_clean()  # a finish the file has
        i.model_3d = SimpleUploadedFile("cinel.glb", (MODELE / "cinel.glb").read_bytes())
        with self.assertRaisesMessage(ValidationError, "This model has a single finish"):
            i.full_clean()

    # ---------- the whole sample data, as the README loads it ----------

    def test_date_exemplu_complete(self):
        """incarca_date, then the 50 random instruments as plain SQL, then modele_si_poze: all of
        them end up with a model and a picture. The SQL doesn't name the 3D columns, so it needs
        their default in the table itself (db_default in models.py)."""
        call_command("incarca_date", stdout=StringIO())
        sql = (Path(settings.BASE_DIR) / "date_exemplu" / "inserturi_instrumente.sql").read_text(encoding="utf-8")
        # BEGIN and COMMIT out: the test already runs inside a transaction of its own
        comenzi = [c for c in sql.split(";\n") if c.strip() and c.strip() not in ("BEGIN", "COMMIT;", "COMMIT")]
        with connection.cursor() as cursor:
            for comanda in comenzi:
                if "INSERT" in comanda:
                    cursor.execute(comanda)
        self.assertEqual(Instrument.objects.count(), 83)
        self.ruleaza()
        self.assertFalse(Instrument.objects.filter(model_3d="").exists())
        self.assertFalse(Instrument.objects.filter(image__isnull=True).exists())
        # the catalogue's own instruments each have more views to look at
        din_catalog = Instrument.objects.filter(name__in=[
            "Fender Player II Stratocaster", "Gibson Les Paul Standard 50s, Gold Top", "Yamaha C40 II", "Yamaha TRBX304",
            "Roland FP-30X, White", "Nord Electro 6D 61, Red", "Roland TD-07KV", "Pearl Sensitone Steel snare, 14 x 5 in",
        ])
        self.assertEqual(din_catalog.count(), 8)
        self.assertEqual([i.name for i in din_catalog if not i.pictures.exists()], [])

    def test_finisajele_fisierelor(self):
        self.assertEqual(finisaje_glb(MODELE / "cinel.glb"), [])
        self.assertEqual(finisaje_glb(MODELE / "chitara-acustica.glb")[0], "Natural")
        self.assertEqual(len(finisaje_glb(MODELE / "chitara-electrica-stangaci.glb")), 10)
        self.assertEqual(finisaje_glb(Path(DOSAR_MEDIA) / "nu-exista.glb"), [])
