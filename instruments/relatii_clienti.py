"""Lab 11, task 4: is the customer service department answering the phone now?

Its hours are in a data file, settings.PROGRAM_RELATII_CLIENTI (instruments/date/relatii_clienti.json):
for each day of the week, from when until when, or null when it's closed. The file is read again
only when it changes (its modification time), so the footer of every page costs no disk read.

The context processor relatii_clienti (context_processors.py) gives every page stare(), and the
footer (baza.html) shows its text: open now, until the end of today's interval; or not available.
The hours are the shop's, in its time zone (settings.TIME_ZONE), whatever language the page is in.
"""
import json
from datetime import time
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _

ZILE = ["luni", "marti", "miercuri", "joi", "vineri", "sambata", "duminica"]  # weekday() 0 → Monday

_citit = {"modificat": None, "program": None}


def _ora(text):
    ore, minute = (int(x) for x in text.split(":"))
    return time(ore, minute)


def program():
    """{"luni": (08:00, 18:00), ..., "sambata": None}, and the department's phone."""
    fisier = Path(settings.PROGRAM_RELATII_CLIENTI)
    modificat = fisier.stat().st_mtime
    if _citit["modificat"] != modificat:
        date = json.loads(fisier.read_text(encoding="utf-8"))
        zile = {}
        for zi in ZILE:
            interval = date["program"].get(zi)
            zile[zi] = (_ora(interval["de_la"]), _ora(interval["pana_la"])) if interval else None
        _citit.update(modificat=modificat, program={"zile": zile, "telefon": date.get("telefon", "")})
    return _citit["program"]


def stare(acum=None):
    """{"deschis": bool, "pana_la": "18:00" or None, "text": the footer's sentence, "cheie": a short
    name for this state (the profile page's cache key uses it), "telefon": ...}."""
    acum = acum or timezone.localtime()
    date = program()
    interval = date["zile"][ZILE[acum.weekday()]]
    deschis = interval is not None and interval[0] <= acum.time() < interval[1]
    if deschis:
        pana_la = interval[1].strftime("%H:%M")
        text = _('You can contact the "Customer service" department today until %(ora)s (Romania time).') % {"ora": pana_la}
        cheie = "deschis-" + pana_la.replace(":", "")
    else:
        pana_la = None
        text = _('The "Customer service" department is unavailable at this hour.')
        cheie = "inchis"
    return {"deschis": deschis, "pana_la": pana_la, "text": text, "cheie": cheie, "telefon": date["telefon"]}
