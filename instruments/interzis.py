"""Lab 8, task 1: the 403 page ("you may not open this"), one template for every refusal.

raspuns_403() is what the views return when a visitor lacks a permission, with their own title
and message (adding an instrument, the offer page...). handler403 (resonance/urls.py) sends any
other PermissionDenied here too. Each one is counted in the session; past settings.N_MAX_403 the
page warns, in red. In Romanian, its texts are the ones the lab dictates ("Eroare 403", "Salut
preastimate anonim"); in English, their translations.
"""
import logging

from django.conf import settings
from django.http import HttpResponseForbidden
from django.template.loader import render_to_string
from django.utils.translation import gettext as _

jurnal = logging.getLogger(__name__)

# how many 403 pages this session has reached
CHEIE_SESIUNE = "accesari_403"


def raspuns_403(request, titlu="", mesaj_personalizat=""):
    """The 403 page, as an HttpResponseForbidden. titlu empty: the page says "Error 403" ("Eroare 403")."""
    numar = request.session.get(CHEIE_SESIUNE, 0) + 1
    request.session[CHEIE_SESIUNE] = numar
    if numar == settings.N_MAX_403 + 1:
        jurnal.warning("A session reached %d forbidden pages; the last one: %s", numar, request.path)
    return HttpResponseForbidden(render_to_string("instruments/403.html", {
        "titlu": titlu,
        "mesaj_personalizat": mesaj_personalizat,
        "accesari_403": numar,
        "n_max_403": settings.N_MAX_403,
    }, request=request))


def eroare_403(request, exception=None):
    """handler403: a PermissionDenied raised anywhere. Its text, if it has one, is the message."""
    return raspuns_403(request, mesaj_personalizat=str(exception or ""))


def interzis(request):
    """/interzis: straight to the 403 page, to see it (the lab's way of testing it)."""
    return raspuns_403(request, mesaj_personalizat=_("This address is here only to show the page for forbidden access."))
