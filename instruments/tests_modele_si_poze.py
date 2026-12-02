"""The sample 3D models and pictures (manage.py modele_si_poze) and the model's finish field.
Run with the others:  python manage.py test instruments

The copies go to a temporary folder (override_settings(MEDIA_ROOT=...)), never to media/.
"""
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings

from .management.commands.modele_si_poze import CREDIT
from .models import Brand, Category, Instrument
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
             "chitara-electrica", "Cherry", "chitara-electrica-cherry.webp"),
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
        pagina = self.client.get(i.get_absolute_url()).content.decode()
        self.assertIn('variant-name="Ocean Blue"', pagina)
        self.assertIn('src="/media/exemplu/poze/chitara-electrica-ocean-blue.webp"', pagina)  # the "Picture" choice
        self.assertIn('value="foto"> Picture</label>', pagina)

    def test_finisajul_trebuie_sa_existe_in_model(self):
        i = Instrument(name="X", description="x", price=1, condition="used",
                       category=self.categorii["Basses"], brand=self.brand, model_3d_variant="Purple Haze")
        with self.assertRaisesMessage(ValidationError, "Upload a 3D model first"):
            i.full_clean()
        i.model_3d = SimpleUploadedFile("bas.glb", (MODELE / "chitara-bas.glb").read_bytes())
        with self.assertRaisesMessage(ValidationError, "This model's finishes are: Ocean Blue, Black, Sunburst"):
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
        self.assertEqual(Instrument.objects.count(), 60)
        self.ruleaza()
        self.assertFalse(Instrument.objects.filter(model_3d="").exists())
        self.assertFalse(Instrument.objects.filter(image__isnull=True).exists())

    def test_finisajele_fisierelor(self):
        self.assertEqual(finisaje_glb(MODELE / "cinel.glb"), [])
        self.assertEqual(finisaje_glb(MODELE / "chitara-acustica.glb")[0], "Natural")
        self.assertEqual(len(finisaje_glb(MODELE / "chitara-electrica-stangaci.glb")), 10)
        self.assertEqual(finisaje_glb(Path(DOSAR_MEDIA) / "nu-exista.glb"), [])
