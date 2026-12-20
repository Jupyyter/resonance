"""The site's two versions: the normal one, and the lab version.

The labs ask for some things a real shop wouldn't have: a 50% banner that comes up by chance, the
instrument of the day on several pages, the cart's controls on every card, an order placed by one
click, with no address and no payment. The lab version has them, the way the labs ask for them. The
normal version, the one every visitor starts with, leaves them out.

The button at the bottom of every page (baza.html) goes from one to the other. The choice is kept in
this browser, in a cookie, like the language: logging in or out doesn't change it.

In the templates, {% if laborator %} (context_processors.versiune); in Python,
versiuni.laborator(request). What's different, and which lab asks for it: docs/versiuni.md.
"""
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

COOKIE = "versiune"
LABORATOR = "laborator"  # its only value: without the cookie, the normal version


def laborator(request):
    """True when this browser is on the lab version."""
    return request.COOKIES.get(COOKIE) == LABORATOR


@require_POST
def schimba(request):
    """/versiune, the footer's button: versiune=laborator, or anything else for the normal one, then
    back to the page it was pressed on (next). The button says which version it goes to, instead of
    "the other one", so pressing it on a page left open from before does what it says."""
    inapoi = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(inapoi, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        inapoi = "instruments:index"  # never to another site, whatever the form was made to send
    raspuns = redirect(inapoi)
    if request.POST.get("versiune") == LABORATOR:
        raspuns.set_cookie(COOKIE, LABORATOR, max_age=settings.LANGUAGE_COOKIE_AGE, httponly=True, samesite="Lax")
        messages.info(request, _("You're on the lab version of the site. It has everything the university labs ask for, "
                                 "even what a real shop would leave out."))
    else:
        raspuns.delete_cookie(COOKIE, samesite="Lax")
        messages.info(request, _("You're back on the normal version of the site."))
    return raspuns
