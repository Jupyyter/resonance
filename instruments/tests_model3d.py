"""The 3D models: the upload check, the product page, the badge on the cards, and incarca_date.
Run with the others:  python manage.py test instruments

Uploads go to a temporary folder (override_settings(MEDIA_ROOT=...)), so the tests never touch
the real media/ folder.
"""
import mimetypes
import shutil
import struct
import tempfile
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import Brand, Category, Instrument
from .validatori import MARIME_MAXIMA_MODEL, model_glb

DOSAR_MEDIA = tempfile.mkdtemp()


def glb(continut=b"", versiune=2):
    """The smallest file that starts like a real .glb: "glTF", the version, the total length."""
    return struct.pack("<4sII", b"glTF", versiune, 12 + len(continut)) + continut


@override_settings(MEDIA_ROOT=DOSAR_MEDIA)
class Model3DTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categorie = Category.objects.create(name="Guitars", description="Six strings.", icon="guitar")
        cls.brand = Brand.objects.create(name="Fender", country="USA")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DOSAR_MEDIA, ignore_errors=True)

    def instrument(self, **campuri):
        # "used": a new instrument would also need a distributor (a rule from Lab 6)
        return Instrument.objects.create(
            name=campuri.pop("name", "Test guitar"), description="Plays.", price=1000, condition="used",
            category=self.categorie, brand=self.brand, **campuri,
        )

    def cu_model(self, **campuri):
        i = self.instrument(**campuri)
        i.model_3d.save("test.glb", SimpleUploadedFile("test.glb", glb(b"    ")))
        return i

    # ---------- the upload check ----------

    def verifica(self, nume, continut, marime=None):
        """full_clean() on an instrument with this file uploaded: the same checks as the admin."""
        i = Instrument(name="X", description="x", price=1, condition="used", category=self.categorie, brand=self.brand)
        fisier = SimpleUploadedFile(nume, continut)
        if marime:
            fisier.size = marime  # pretends: no need to make a real 20 MB file
        i.model_3d = fisier
        i.full_clean()

    def test_un_glb_adevarat_trece(self):
        self.verifica("chitara.glb", glb(b"    "))

    def test_refuzuri(self):
        cazuri = [
            ("another extension", "chitara.obj", glb(), "Upload a .glb file"),
            ("renamed, not a .glb", "chitara.glb", b"PK\x03\x04 a zip file", "isn't a glTF 2 binary"),
            ("glTF version 1", "chitara.glb", glb(versiune=1), "isn't a glTF 2 binary"),
            ("empty", "chitara.glb", b"", "isn't a glTF 2 binary"),
        ]
        for nume, fisier, continut, mesaj in cazuri:
            with self.subTest(nume), self.assertRaises(ValidationError) as eroare:
                self.verifica(fisier, continut)
            self.assertIn(mesaj, str(eroare.exception))

    def test_prea_mare(self):
        with self.assertRaises(ValidationError) as eroare:
            self.verifica("mare.glb", glb(), marime=MARIME_MAXIMA_MODEL + 1)
        self.assertIn("the most a product page can load quickly is 20 MB", str(eroare.exception))

    def test_un_fisier_deja_salvat_nu_mai_e_citit(self):
        # checked when it was uploaded; afterwards, saving the instrument doesn't open it again
        i = self.cu_model()
        model_glb(i.model_3d)

    # ---------- the product page ----------

    def test_pagina_cu_model(self):
        i = self.cu_model(model_3d_credit="Ana Pop, CC BY 4.0")
        pagina = self.client.get(i.get_absolute_url()).content.decode()
        self.assertIn("<model-viewer", pagina)
        self.assertIn(f'src="{i.model_3d.url}"', pagina)
        self.assertIn('alt="3D model of the Test guitar"', pagina)
        self.assertIn("js/vendor/model-viewer.min.js", pagina)
        self.assertIn("3D model: Ana Pop, CC BY 4.0", pagina)
        self.assertNotIn('name="vedere"', pagina)  # no photo, so nothing to switch to

    def test_pagina_fara_model(self):
        pagina = self.client.get(self.instrument().get_absolute_url()).content.decode()
        self.assertNotIn("<model-viewer", pagina)
        self.assertNotIn("model-viewer.min.js", pagina)  # the 1 MB script loads only where it's used
        self.assertIn("imagine-indisponibila.svg", pagina)

    def test_comutator_cand_are_si_poza(self):
        i = self.cu_model()
        i.image.save("poza.png", SimpleUploadedFile("poza.png", b"\x89PNG"))
        pagina = self.client.get(i.get_absolute_url()).content.decode()
        self.assertIn('value="model" checked', pagina)
        self.assertIn('value="foto"', pagina)
        # the model from the start: no picture standing in for it while it loads, and it's fetched with the page
        self.assertNotIn("poster=", pagina)
        self.assertIn(f'<link rel="preload" href="{i.model_3d.url}" as="fetch" crossorigin>', pagina)

    def test_insigna_pe_carduri(self):
        self.cu_model(name="Cu model")
        self.instrument(name="Fara model")
        pagina = self.client.get("/produse").content.decode()
        self.assertEqual(pagina.count('class="insigna-3d"'), 1)
        self.assertIn("Cu model<span class=\"vizual-ascuns\">, with a 3D model</span>", pagina)

    def test_tipurile_de_fisier(self):
        # set in settings.py; the development server announces these types for static and media files
        self.assertEqual(mimetypes.guess_type("model-viewer.min.js")[0], "text/javascript")
        self.assertEqual(mimetypes.guess_type("chitara.glb")[0], "model/gltf-binary")

    # ---------- the sample data ----------

    def test_incarca_date_pune_modelele(self):
        call_command("incarca_date", stdout=StringIO())
        call_command("incarca_date", stdout=StringIO())  # a second run reuses the copied files
        bas = Instrument.objects.get(name="Fender Player II Precision Bass LH")
        self.assertEqual(bas.model_3d.name, "exemplu/modele3d/chitara-bas-stangaci.glb")
        self.assertTrue(Path(bas.model_3d.path).read_bytes().startswith(b"glTF"))
        # incarca_date ends with modele_si_poze: every sample instrument has a model and a picture
        self.assertFalse(Instrument.objects.filter(model_3d="").exists())
        self.assertFalse(Instrument.objects.filter(image__isnull=True).exists())
        # each file copied once, even when instruments share it: a second copy would get a
        # random ending added by Django, like chitara-electrica_x7Kp2Qa.glb
        modele = Path(settings.BASE_DIR) / "date_exemplu" / "modele3d"
        for copie in (Path(DOSAR_MEDIA) / "exemplu" / "modele3d").iterdir():
            self.assertTrue((modele / copie.name).exists(), copie.name)
