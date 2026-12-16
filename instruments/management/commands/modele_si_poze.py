"""python manage.py modele_si_poze: gives every instrument that has no 3D model or picture of its
own a sample one, from date_exemplu/modele3d/ and date_exemplu/poze/.

Which model: by words in the instrument's name (a snare, a cymbal, a Les Paul...), otherwise by
its category. Left-handed instruments get the mirrored model. Which finish: the one named in the
instrument's name or description, like "Fender Player Mustang, Ocean Blue", if the model has it;
otherwise the model's first one (drum kits get one picked from their name, so they don't all look
alike). The picture is the same model in the same finish.

Your own uploads are never touched. A model counts as a sample only while its credit is the
sample credit below; a picture only while it's in media/exemplu/. Samples are brought up to date
on every run, so after remaking them (genereaza_modele.py, genereaza_poze.py) one run is enough.

    python manage.py modele_si_poze            give them out (incarca_date runs this at its end)
    python manage.py modele_si_poze --scoate   take every sample away again, for a real shop
"""
import re
import zlib
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from instruments.models import Instrument
from instruments.validatori import finisaje_glb
from instruments.vocabular import CREDIT_EXEMPLU

DOSAR = Path(settings.BASE_DIR) / "date_exemplu"
CREDIT = CREDIT_EXEMPLU  # shown translated under the model (vocabular.py)
MEDIA = "exemplu"  # the copies go to media/exemplu/modele3d/ and media/exemplu/poze/

# For each category: its usual model, then (words in the name, another model) rules. The first
# rule with a word in the instrument's name wins. Names are compared in lowercase.
REGULI = {
    "Electric guitars": ("chitara-electrica", [
        (("les paul", "telecaster", "single cut", "singlecut"), "chitara-electrica-singlecut"),
    ]),
    "Acoustic guitars": ("chitara-acustica", []),
    "Basses": ("chitara-bas", []),
    "Keyboards and synthesizers": ("sintetizator", [
        (("piano", "p-", "rd-", "cp"), "pian-digital"),  # P-145, FP-30X, RD-88, CP73
    ]),
    "Drums and percussion": ("set-tobe", [
        (("snare",), "toba-mica"),
        (("hi-hat", "hihat"), "hi-hat"),
        (("crash", "ride", "splash", "china", "cymbal"), "cinel"),
        (("spd", "octapad", "sampling pad", "sample pad"), "pad"),
        (("td-", "dtx", "electronic", "e-kit"), "set-tobe-electronice"),
    ]),
}
VARIATE = ("set-tobe", "toba-mica")  # with no finish in their text, these get one picked by name


def nume_poza(model, finisaj):
    """The picture's file name, as genereaza_poze.py writes it: chitara-bas-ocean-blue.webp"""
    return f"{model}-{finisaj.lower().replace(' ', '-')}.webp" if finisaj else f"{model}.webp"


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
        modele = poze = proprii = 0
        fara_regula = []

        for instrument in Instrument.objects.select_related("category").order_by("name"):
            alegere = self.alege(instrument)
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
            if campuri:
                instrument.save(update_fields=campuri)

        self.stdout.write(f"Sample 3D models: {modele}; pictures: {poze}.")
        if proprii:
            self.stdout.write(f"Kept {proprii} 3D model(s) of your own.")
        for instrument in fara_regula:
            self.stdout.write(self.style.WARNING(
                f"No sample model for {instrument.name} ({instrument.category.name}): "
                "add a rule for its category in REGULI, in management/commands/modele_si_poze.py."
            ))

    def alege(self, instrument):
        """(model, finish) for this instrument, or None when no rule covers its category."""
        regula = REGULI.get(instrument.category.name)
        if regula is None:
            return None
        model, alte_reguli = regula
        nume = instrument.name.lower()
        for cuvinte, altul in alte_reguli:
            if any(cuvant in nume for cuvant in cuvinte):
                model = altul
                break
        if instrument.left_handed and f"{model}-stangaci" in self.modele:
            model += "-stangaci"

        finisaje = self.modele.get(model)
        if finisaje is None:
            return None
        if not finisaje:
            return model, None  # a model with a single look
        # longest names first, so "Candy Apple Red" is found before a shorter name inside it
        for text in (instrument.name, instrument.description):
            for finisaj in sorted(finisaje, key=len, reverse=True):
                if re.search(rf"\b{re.escape(finisaj)}\b", text, re.IGNORECASE):
                    return model, finisaj
        if model in VARIATE:
            # crc32 gives the same number for the same name every time (Python's hash() doesn't)
            return model, finisaje[zlib.crc32(instrument.name.encode()) % len(finisaje)]
        return model, finisaje[0]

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
        self.stdout.write(f"Took away {modele} sample 3D model(s) and {poze} sample picture(s).")
        self.stdout.write(f"The copies are still in media/{MEDIA}/: delete that folder if you don't need them.")
