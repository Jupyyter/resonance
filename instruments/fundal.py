"""The work nobody clicks for: moving orders along their journey, and closing the payments that
were never finished. A real shop runs it as a separate process; here it's a loop of a few lines.

- python manage.py runserver starts it by itself, in a background thread (apps.py), so while
  developing everything just happens.
- python manage.py livrari runs it on its own, the way it would run next to a real server.

One pass (o_tura) does both jobs; the loop repeats it every pauza() seconds. Each job is safe to run
from two places at once (see livrare.py and comenzi.py), so the thread and the command can't step
on each other.
"""
import logging
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

jurnal = logging.getLogger(__name__)

PLATI_LA = 60  # the unfinished payments are checked with Stripe once a minute: it's a call per order


def pauza():
    """Seconds between two passes. An order's steps are hours apart; sped up, only seconds."""
    return 3 if settings.DELIVERY_SPEED > 1 else 30


def o_tura(cu_platile=True):
    """One pass: every order's journey up to now, then (cu_platile) the payments still open.
    Returns (steps written, orders whose payment was settled)."""
    from . import livrare, plati
    from .models import Order

    pasi = livrare.avanseaza_toate()
    platite = 0
    if cu_platile and plati.configurat():
        # only the ones that have waited a little: the customer may still be on Stripe's page
        prag = timezone.now() - timedelta(minutes=2)
        for comanda in Order.objects.filter(status=Order.Status.PLACED, placed_at__lt=prag):
            try:
                if plati.sincronizeaza(comanda):
                    platite += 1
            except Exception:
                jurnal.warning("Couldn't check order %s with Stripe.", comanda.numar, exc_info=True)
    return pasi, platite


def bucla(opreste=None):
    """o_tura() every pauza() seconds, until opreste (a threading.Event) is set, if there is one."""
    ultima_plata = 0.0
    while not (opreste and opreste.is_set()):
        try:
            close_old_connections()  # a connection left from the last pass may have been closed by the database
            cu_platile = time.monotonic() - ultima_plata >= PLATI_LA
            o_tura(cu_platile)
            if cu_platile:
                ultima_plata = time.monotonic()
        except Exception:
            jurnal.exception("The background loop failed this time; it goes on.")
        finally:
            close_old_connections()
        time.sleep(pauza())


def porneste():
    """Starts the loop in a daemon thread: it stops by itself when the server stops."""
    fir = threading.Thread(target=bucla, name="resonance-livrari", daemon=True)
    fir.start()
    return fir
