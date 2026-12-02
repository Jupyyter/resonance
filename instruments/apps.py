import os
import sys

from django.apps import AppConfig


class InstrumentsConfig(AppConfig):
    name = "instruments"
    verbose_name = "Shop"  # the heading of this app's tables in the admin

    def ready(self):
        """The signals (semnale.py), always; then, when the development server starts, what's set
        up and the background loop (fundal.py).

        runserver runs the site in a second process, which it restarts when a file changes; the
        first one only watches the files. RUN_MAIN is set in the second one, so the loop and the
        message start once, there. With --noreload there's only one process.
        """
        from django.contrib.auth import get_user_model
        from django.contrib.auth.signals import user_logged_in, user_logged_out
        from django.db.models.signals import m2m_changed, post_migrate

        from . import grupuri, semnale

        # after any app's migrations, so the permissions of every app exist by the last one
        post_migrate.connect(grupuri.actualizeaza_grupuri, dispatch_uid="instruments_grupuri")
        m2m_changed.connect(semnale.grup_nou_staff, sender=get_user_model().groups.through, dispatch_uid="instruments_staff")
        user_logged_in.connect(semnale.fara_oferta, dispatch_uid="instruments_oferta_login")
        user_logged_out.connect(semnale.fara_oferta, dispatch_uid="instruments_oferta_logout")

        if len(sys.argv) < 2 or sys.argv[1] != "runserver":
            return  # migrate, test, shell...: no loop
        if os.environ.get("RUN_MAIN") != "true" and "--noreload" not in sys.argv:
            return
        from . import fundal, plati
        from django.conf import settings

        email = settings.MAILERS["default"]["BACKEND"].endswith("smtp.EmailBackend")
        print(
            "Resonance:\n"
            f"  emails: {'sent through ' + settings.MAILERS['default']['OPTIONS']['username'] if email else 'printed here, not sent (no EMAIL_HOST_USER in .env, docs/email.md)'}\n"
            f"  card payments: {('on, Stripe sandbox' if plati.in_sandbox() else 'on, LIVE Stripe') if plati.configurat() else 'off (no STRIPE_SECRET_KEY in .env, docs/plati.md)'}\n"
            f"  deliveries: one hour of a real one lasts {settings.DELIVERY_SECONDS_PER_HOUR:g} seconds; moved along in the background",
            flush=True,
        )
        fundal.porneste()
