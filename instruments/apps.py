import os
import sys

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class InstrumentsConfig(AppConfig):
    name = "instruments"
    verbose_name = _("Shop")  # the heading of this app's tables in the admin

    def ready(self):
        """The signals (semnale.py, and lab 11's note.py), always; then, when the development server starts, what's set
        up, the background loop (fundal.py) and the scheduled tasks (programare.py, lab 9).

        runserver runs the site in a second process, which it restarts when a file changes; the
        first one only watches the files. RUN_MAIN is set in the second one, so the loop and the
        message start once, there. With --noreload there's only one process.
        """
        from django.contrib.auth import get_user_model
        from django.contrib.auth.signals import user_logged_in, user_logged_out
        from django.contrib.auth.models import Group
        from django.db.models.signals import m2m_changed, post_delete, post_migrate, post_save

        from . import grupuri, note, semnale
        from .models import Address, Category, Instrument, Order, Profile

        # after any app's migrations, so the permissions of every app exist by the last one
        post_migrate.connect(grupuri.actualizeaza_grupuri, dispatch_uid="instruments_grupuri")
        m2m_changed.connect(semnale.grup_nou_staff, sender=get_user_model().groups.through, dispatch_uid="instruments_staff")
        user_logged_in.connect(semnale.fara_oferta, dispatch_uid="instruments_oferta_login")
        user_logged_out.connect(semnale.fara_oferta, dispatch_uid="instruments_oferta_logout")
        # lab 11, task 1: the cache entries that a change makes wrong are deleted (cache_site.py)
        User = get_user_model()
        for semnal in (post_save, post_delete):
            for model in (Category, Instrument):
                semnal.connect(semnale.categorii_schimbate, sender=model, dispatch_uid=f"cache_meniu_{semnal is post_save}_{model.__name__}")
            for model in (Profile, Address):
                semnal.connect(semnale.profil_schimbat, sender=model, dispatch_uid=f"cache_profil_{semnal is post_save}_{model.__name__}")
        post_save.connect(semnale.cont_schimbat, sender=User, dispatch_uid="cache_cont")
        for legatura in (User.groups.through, User.user_permissions.through, Group.permissions.through):
            m2m_changed.connect(semnale.permisiuni_schimbate, sender=legatura, dispatch_uid=f"cache_staff_{legatura.__name__}")
        # lab 11, task 2: a confirmed order of an account starts the monthly rating requests (note.py)
        post_save.connect(note.dupa_comanda, sender=Order, dispatch_uid="note_dupa_comanda")

        if len(sys.argv) < 2 or sys.argv[1] != "runserver":
            return  # migrate, test, shell...: no loop
        if os.environ.get("RUN_MAIN") != "true" and "--noreload" not in sys.argv:
            return
        from . import fundal, plati, programare
        from django.conf import settings

        email = settings.MAILERS["default"]["BACKEND"].endswith("smtp.EmailBackend")
        print(
            "Resonance:\n"
            f"  emails: {'sent through ' + settings.MAILERS['default']['OPTIONS']['username'] if email else 'printed here, not sent (no EMAIL_HOST_USER in .env, docs/email.md)'}\n"
            f"  card payments: {('on, Stripe sandbox' if plati.in_sandbox() else 'on, LIVE Stripe') if plati.configurat() else 'off (no STRIPE_SECRET_KEY in .env, docs/plati.md)'}\n"
            f"  deliveries: {'in real time, one or two working days' if settings.DELIVERY_SPEED == 1 else f'{settings.DELIVERY_SPEED:g} times faster than in real life (DELIVERY_SPEED in .env)'}; moved along in the background\n"
            "  scheduled tasks (lab 9): on; python manage.py programare --lista shows when each runs",
            flush=True,
        )
        fundal.porneste()
        programare.porneste()
