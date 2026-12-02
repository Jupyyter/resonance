"""python manage.py verifica_date

Checks that the database has the rows Lab 3 asks for: 10 instruments and 5 in every other table.
Django finds this command because of where the file is (an installed app's management/commands/
folder), names it after the file, and runs the handle() method of the class called Command.
"""
from django.core.management.base import BaseCommand, CommandError

from instruments.models import Brand, Category, Distributor, Instrument, Recording, Service

MINIME = {Instrument: 10, Category: 5, Brand: 5, Distributor: 5, Service: 5, Recording: 5}


class Command(BaseCommand):
    # shown by: python manage.py help verifica_date
    help = "Checks that every table has the rows Lab 3 asks for."

    def add_arguments(self, parser):
        # the command's own options, read like any command-line program's (argparse)
        parser.add_argument("--minim", type=int, help="One minimum for every table, instead of the lab's.")

    def handle(self, *args, **options):
        lipsa = 0
        for model, minim in MINIME.items():
            minim = options["minim"] or minim
            numar = model.objects.count()  # SELECT COUNT(*) on the model's table
            nume = model._meta.verbose_name_plural
            if numar >= minim:
                # self.stdout instead of print(), so tests can capture the output; style adds colour
                self.stdout.write(self.style.SUCCESS(f"{nume}: {numar} (minimum {minim})"))
            else:
                lipsa += 1
                self.stdout.write(self.style.ERROR(f"{nume}: {numar}, needs {minim - numar} more"))
        if lipsa:
            # prints the message in red and ends the program with an error code
            raise CommandError(f"{lipsa} tables don't have enough rows yet.")
        self.stdout.write(self.style.SUCCESS("Everything Lab 3 asks for is there."))
