"""python manage.py livrari

The background work on its own (fundal.py): orders move along their journey, their emails go,
returns are refunded, and payments left unfinished on Stripe are settled.

The development server already does this in a thread, so you need this command only on a real
server (where it runs as its own process, next to the site), or with --o-data from a schedule.
"""
from django.core.management.base import BaseCommand

from instruments import fundal


class Command(BaseCommand):
    help = "Moves the orders along their journey and settles unfinished payments."

    def add_arguments(self, parser):
        parser.add_argument("--o-data", action="store_true", help="One pass, then stop (for a schedule).")

    def handle(self, *args, **options):
        if options["o_data"]:
            pasi, platite = fundal.o_tura()
            self.stdout.write(self.style.SUCCESS(f"Steps written: {pasi}. Payments settled: {platite}."))
            return
        self.stdout.write(f"Moving orders along every {fundal.pauza()} seconds. Ctrl+C to stop.")
        try:
            fundal.bucla()
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")
