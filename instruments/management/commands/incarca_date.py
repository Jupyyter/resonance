"""python manage.py incarca_date: loads the sample data from date_exemplu/date.json.

The recordings the rows point to are in date_exemplu/ too; they're copied into media/, as if
they had been uploaded in the admin. At the end it runs modele_si_poze, which gives the
instruments their sample 3D models and pictures.

Every file in management/commands/ becomes a manage.py command named after the file, like
migrate or runserver. Django runs the class called Command.

Each row goes through full_clean() before saving, the same checks the admin runs, so bad data
stops with the same messages. Rows are matched by name (recordings by instrument and number),
so running the command again updates them instead of adding copies. It all happens in one
transaction: if any row is wrong, nothing is saved.
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from instruments.models import Brand, Category, Distributor, Instrument, Recording, Service

DOSAR = Path(settings.BASE_DIR) / "date_exemplu"
# where each kind of sample file is, by the field that stores it
DOSARE_FISIERE = {"audio_file": DOSAR / "inregistrari"}


class Command(BaseCommand):
    help = "Loads the sample data from date_exemplu/date.json (can be run again safely)."

    def add_arguments(self, parser):
        parser.add_argument("--fisier", default=DOSAR / "date.json", type=Path, help="Another JSON file to load.")

    def handle(self, *args, **options):
        fisier = options["fisier"]
        try:
            date = json.loads(fisier.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise CommandError(f"Can't find {fisier}.")

        self.raport = []
        with transaction.atomic():
            # The order matters: instruments point to categories, brands, distributors and services.
            for camp, model in [
                ("categories", Category),
                ("brands", Brand),
                ("distributors", Distributor),
                ("services", Service),
            ]:
                for rand in date.get(camp, []):
                    self.salveaza(model, {"name": rand["name"]}, rand)
                self.raporteaza(model, len(date.get(camp, [])))

            for rand in date.get("instruments", []):
                rand = dict(rand)
                servicii = rand.pop("services", [])
                rand["category"] = self.gaseste(Category, rand["category"])
                rand["brand"] = self.gaseste(Brand, rand["brand"])
                rand["distributor"] = self.gaseste(Distributor, rand.get("distributor"))
                instrument = self.salveaza(Instrument, {"name": rand["name"]}, rand)
                # many-to-many links can only be set once the instrument has an id, so after saving
                instrument.services.set([self.gaseste(Service, nume) for nume in servicii])
            self.raporteaza(Instrument, len(date.get("instruments", [])))

            for rand in date.get("recordings", []):
                rand = dict(rand)
                fisiere = {"audio_file": rand.pop("audio_file")}
                rand["instrument"] = self.gaseste(Instrument, rand["instrument"])
                self.salveaza(Recording, {"instrument": rand["instrument"], "number": rand["number"]}, rand, fisiere)
            self.raporteaza(Recording, len(date.get("recordings", [])))

        # printed only now: until the transaction ends, nothing is really saved
        for linie in self.raport:
            self.stdout.write(linie)
        call_command("modele_si_poze", stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS("Done. Everything is in the admin now."))

    def salveaza(self, model, cheie, valori, fisiere=None):
        """Finds the row by its key (or starts a new one), sets its values, checks it, saves it.
        fisiere: {field: file name} for the file fields, like {"audio_file": "bas-fingerstyle.wav"}."""
        obiect = model.objects.filter(**cheie).first() or model(**cheie)
        for camp, valoare in valori.items():
            setattr(obiect, camp, valoare)

        for camp, nume_fisier in (fisiere or {}).items():
            fisier = getattr(obiect, camp)
            # where an upload of this file ends up, like media/inregistrari/<name>
            destinatie = model._meta.get_field(camp).upload_to + nume_fisier
            if fisier.name == destinatie:
                continue
            if fisier.storage.exists(destinatie):
                fisier.name = destinatie  # copied by an earlier run: reuse it
                continue
            sursa = DOSARE_FISIERE[camp] / nume_fisier
            if not sursa.exists():
                raise CommandError(f"Can't find the file {sursa}.")
            with sursa.open("rb") as f:
                # copies the file into media/, exactly like an upload in the admin
                fisier.save(nume_fisier, File(f), save=False)

        try:
            obiect.full_clean()
        except ValidationError as eroare:
            # errors that belong to no single field (the constraints) come under "__all__"
            mesaje = "; ".join(
                (f"{camp}: " if camp != "__all__" else "") + " ".join(m) for camp, m in eroare.message_dict.items()
            )
            raise CommandError(f"{model._meta.verbose_name} {cheie}: {mesaje}")
        obiect.save()
        return obiect

    def gaseste(self, model, nume):
        """The row with this name, for a link (None stays None, for an empty distributor)."""
        if nume is None:
            return None
        try:
            return model.objects.get(name=nume)
        except model.DoesNotExist:
            raise CommandError(f"There's no {model._meta.verbose_name} named {nume!r} in the file.")

    def raporteaza(self, model, numar):
        self.raport.append(f"{model._meta.verbose_name_plural.capitalize()}: {numar}")
