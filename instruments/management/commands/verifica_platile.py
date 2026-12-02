"""python manage.py verifica_platile

Asks Stripe about every order still held for its card payment: the paid ones are confirmed
(and start their journey), and those that can't be paid any more are let go: their instruments
back on sale, the order deleted (it was never placed).

The site already does this when a customer comes back, when Stripe's webhook arrives, and in the
background loop (fundal.py). This command is for a schedule, on a server without that loop.
"""
from django.core.management.base import BaseCommand

from instruments import plati
from instruments.models import Order


class Command(BaseCommand):
    help = "Brings the orders waiting for a card payment up to date with Stripe."

    def handle(self, *args, **options):
        if not plati.configurat():
            self.stdout.write("Stripe isn't set up (STRIPE_SECRET_KEY in .env): nothing to check.")
            return
        platite = anulate = 0
        for comanda in Order.objects.filter(status=Order.Status.PLACED):
            schimbare = plati.sincronizeaza(comanda)
            if schimbare == "platita":
                platite += 1
            elif schimbare == "anulata":
                anulate += 1
        self.stdout.write(self.style.SUCCESS(f"Paid since: {platite}. Not paid, let go: {anulate}."))
