"""python manage.py conturi_demo: an account in each staff group of lab 8, with a password you know.

    python manage.py conturi_demo                   passwords made up now, printed once
    python manage.py conturi_demo --parola X        the same password for all of them

The accounts, all with their email confirmed:
    produse      in Administratori_produse: adds, changes and deletes instruments (/produse/adauga)
    site         in Administratori_site: every permission; the only ones who see /info and /log
    moderator    in Moderatori: in the admin, sees the users, changes their names and email, blocks them
    client       an ordinary customer, for the moderator to block and unblock

Being in a group makes an account staff, so the first three can log in to the admin too
(semnale.py). Running it again changes their passwords and puts them back in their groups.
"""
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

from instruments.grupuri import MODERATORI, PRODUSE, SITE, actualizeaza_grupuri

CONTURI = [
    ("produse", "Paul", "Produse", PRODUSE),
    ("site", "Sorina", "Site", SITE),
    ("moderator", "Mihai", "Moderator", MODERATORI),
    ("client", "Corina", "Client", None),
]


class Command(BaseCommand):
    help = "Makes one account in each staff group (lab 8), and a customer, with known passwords."

    def add_arguments(self, parser):
        parser.add_argument("--parola", help="One password for all of them (otherwise each gets a random one).")

    def handle(self, *args, **options):
        actualizeaza_grupuri()  # the groups, in case this database has never run migrate's signal
        User = get_user_model()
        randuri = []
        with transaction.atomic():
            for username, prenume, nume, grup in CONTURI:
                parola = options["parola"] or secrets.token_urlsafe(9)
                utilizator, _ = User.objects.get_or_create(
                    username=username,
                    defaults={"email": f"{username}@resonance.example", "first_name": prenume, "last_name": nume},
                )
                utilizator.set_password(parola)
                utilizator.email_confirmat = True
                utilizator.blocat = False
                utilizator.save()
                if grup:
                    utilizator.groups.add(Group.objects.get(name=grup))  # and staff, through the signal
                randuri.append((username, parola, grup or "a customer"))
        latime = max(len(r[0]) for r in randuri)
        self.stdout.write("The accounts (log in on the site, or the first three in the admin too):")
        for username, parola, grup in randuri:
            self.stdout.write(f"  {username.ljust(latime)}  password: {parola}   ({grup})")
        self.stdout.write(self.style.SUCCESS("Keep the passwords: they aren't shown again."))
