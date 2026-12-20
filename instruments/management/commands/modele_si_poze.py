"""python manage.py modele_si_poze: gives every instrument that has no 3D model or picture of its
own a sample one, from date_exemplu/modele3d/ and date_exemplu/poze/.

Which model and finish: the rules are in instruments/modele_exemplu.py (by words in the
instrument's name, otherwise by its category; the finish named in its name or description). The
main picture is the same model in the same finish, and where the samples have more views of it
(the front, the body, the headstock, the back) those become the gallery on the product page.

Your own uploads are never touched. A model counts as a sample only while its credit is the
sample credit below; a picture only while it's in media/exemplu/. Samples are brought up to date
on every run, so after remaking them (genereaza_modele.py, genereaza_poze.py) one run is enough.

    python manage.py modele_si_poze            give them out (incarca_date runs this at its end)
    python manage.py modele_si_poze --scoate   take every sample away again, for a real shop
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from instruments.modele_exemplu import VEDERI, alege, nume_poza
from instruments.models import Instrument, InstrumentPicture
from instruments.validatori import finisaje_glb
from instruments.vocabular import CREDIT_EXEMPLU

DOSAR = Path(settings.BASE_DIR) / "date_exemplu"
CREDIT = CREDIT_EXEMPLU  # shown translated under the model (vocabular.py)
MEDIA = "exemplu"  # the copies go to media/exemplu/modele3d/ and media/exemplu/poze/


class Command(BaseCommand):
    help = "Gives instruments with no 3D model or picture of their own a sample one (can be run again safely)."

    def add_arguments(self, parser):
        parser.add_argument("--scoate", action="store_true", help="Take every sample model and picture away.")

    def handle(self, *args, **options):
        if options["scoate"]:
            return self.scoate()
        # the sample models, with the finishes each file holds, read from the files themselves
        self.modele = {f.stem: finisaje_glb(f) for f in sorted((DOSAR / "modele3d").glob("*.glb"))}
        self.copiate = {}  # file in date_exemplu: its name in media, copied once per run
        modele = poze = galerie = proprii = 0
        fara_regula = []

        for instrument in Instrument.objects.select_related("category").order_by("name"):
            alegere = alege(instrument.name, instrument.description, instrument.category.name, instrument.left_handed, self.modele)
            if alegere is None:
                fara_regula.append(instrument)
                continue
            model, finisaj = alegere
            campuri = []
            if not instrument.model_3d or instrument.model_3d_credit == CREDIT:
                instrument.model_3d.name = self.copiaza(DOSAR / "modele3d" / f"{model}.glb", "modele3d")
                instrument.model_3d_variant = finisaj or ""
                instrument.model_3d_credit = CREDIT
                campuri += ["model_3d", "model_3d_variant", "model_3d_credit"]
                modele += 1
            else:
                proprii += 1
            poza = DOSAR / "poze" / nume_poza(model, finisaj)
            if (not instrument.image or instrument.image.name.startswith(MEDIA + "/")) and poza.exists():
                instrument.image.name = self.copiaza(poza, "poze")
                campuri.append("image")
                poze += 1
                galerie += self.galerie(instrument, model, finisaj)
            if campuri:
                instrument.save(update_fields=campuri)

        self.stdout.write(f"Sample 3D models: {modele}; pictures: {poze}.")
        if galerie:
            self.stdout.write(f"Gallery pictures: {galerie}.")
        if proprii:
            self.stdout.write(f"Kept {proprii} 3D model(s) of your own.")
        for instrument in fara_regula:
            self.stdout.write(self.style.WARNING(
                f"No sample model for {instrument.name} ({instrument.category.name}): "
                "add a rule for its category in REGULI, in instruments/modele_exemplu.py."
            ))

    def galerie(self, instrument, model, finisaj):
        """The instrument's other sample pictures: the views of this model in this finish that
        date_exemplu/poze/ has, in the gallery's order. The sample ones it had are replaced;
        pictures you added yourself stay. Returns how many it has now."""
        instrument.pictures.filter(image__startswith=MEDIA + "/").delete()
        noi = []
        for vedere, (eticheta, eticheta_ro) in VEDERI.items():
            poza = DOSAR / "poze" / nume_poza(model, finisaj, vedere)
            if poza.exists():
                noi.append(InstrumentPicture(instrument=instrument, image=self.copiaza(poza, "poze"), caption=eticheta,
                                             caption_ro=eticheta_ro, position=len(noi) + 1))
        InstrumentPicture.objects.bulk_create(noi)
        return len(noi)

    def copiaza(self, sursa, tip):
        """Puts a copy of the sample file in media/exemplu/<tip>/ and returns its name there. A copy
        that's already there is reused, or replaced if the sample has changed since."""
        if sursa in self.copiate:
            return self.copiate[sursa]
        destinatie = f"{MEDIA}/{tip}/{sursa.name}"
        continut = sursa.read_bytes()
        if default_storage.exists(destinatie):
            with default_storage.open(destinatie, "rb") as f:
                la_fel = f.read() == continut
            if not la_fel:
                default_storage.delete(destinatie)
        if not default_storage.exists(destinatie):
            with sursa.open("rb") as f:
                destinatie = default_storage.save(destinatie, File(f))
        self.copiate[sursa] = destinatie
        return destinatie

    def scoate(self):
        modele = Instrument.objects.filter(model_3d_credit=CREDIT).update(model_3d="", model_3d_variant="", model_3d_credit="")
        poze = Instrument.objects.filter(image__startswith=MEDIA + "/").update(image=None)
        galerie, _ = InstrumentPicture.objects.filter(image__startswith=MEDIA + "/").delete()
        self.stdout.write(f"Took away {modele} sample 3D model(s) and {poze} sample picture(s).")
        if galerie:
            self.stdout.write(f"Took away {galerie} gallery picture(s) too.")
        self.stdout.write(f"The copies are still in media/{MEDIA}/: delete that folder if you don't need them.")
