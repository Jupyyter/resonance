"""Middleware: code that runs for every request, before the view (and could also run after it).

Django calls the middlewares listed in settings.MIDDLEWARE in order, each wrapping the next,
like layers of an onion around the view.
"""
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.db import connection
from django.urls import reverse
from django.utils import translation
from django.utils.cache import patch_vary_headers
from django.utils.html import format_html
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from .models import Accesare, User

SQL_MAXIM = 300  # the SQL commands kept for one visit, at most (a page that needs more is a bug)


def get_ip(request):
    """The visitor's IP address (the function from the lab).

    Behind a proxy or load balancer (like on a real server), REMOTE_ADDR is the proxy's address
    and the visitor's real address is in the X-Forwarded-For header. Each proxy appends to it,
    so the last entry is the one added by the proxy closest to us. (Anyone can send this
    header themselves, so on a real server you only trust it when your own proxy sets it.)
    """
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR")


class IpMiddleware:
    """Stores the visitor's IP on the request, so every view can read request.ip_client."""

    def __init__(self, get_response):
        self.get_response = get_response  # the next layer (another middleware, or the view)

    def __call__(self, request):
        request.ip_client = get_ip(request)
        return self.get_response(request)


class AccesariMiddleware:
    """Records a visit (an Accesare) for every request to one of the shop's pages.

    process_view runs after Django has found which view will answer, right before calling it,
    so request.resolver_match tells us whose page this is. Only the shop's pages (namespace
    "instruments") are logged: not the admin, and not addresses that match no page at all.
    The visit is left on the request, so a view can use it (request.accesare).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Lab 11, task 3: every SQL command the request sends to the database goes through
        colector (connection.execute_wrapper), which notes it and how long it took. When the page
        is ready, its visit gets the list: one more query (an UPDATE), not counted in it."""
        sql = []
        request.sql_colectat = sql  # the list as it grows: /log shows its own visit's from it

        def colector(execute, comanda, parametri, multe, context):
            inceput = time.perf_counter()
            try:
                return execute(comanda, parametri, multe, context)
            finally:
                if len(sql) < SQL_MAXIM:
                    # the command as Django wrote it, with %s where its values go: the values stay
                    # out, so the table never keeps a password's hash, a session's key or a token
                    sql.append({"sql": comanda, "durata": round((time.perf_counter() - inceput) * 1000, 3)})

        with connection.execute_wrapper(colector):
            raspuns = self.get_response(request)
        accesare = getattr(request, "accesare", None)
        if accesare is not None and sql:
            Accesare.objects.filter(pk=accesare.pk).update(sql=sql)
        return raspuns

    def process_view(self, request, view_func, view_args, view_kwargs):
        # a page's own script asking for an update (the order's journey, every few seconds) isn't a visit
        if request.resolver_match.namespace == "instruments" and request.headers.get("X-Requested-With") != "fetch":
            request.accesare = Accesare.din_cerere(request)
        return None  # None means "carry on": Django goes on to call the view


class ConturiBlocateMiddleware:
    """Lab 8: an account a moderator blocks while it's logged in is logged out at its next page.
    The login form and Google and GitHub refuse it from then on (forms.LoginForm, conturi_externe).
    After AuthenticationMiddleware, which finds request.user, and MessageMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        utilizator = getattr(request, "user", None)
        if utilizator is not None and utilizator.is_authenticated and utilizator.blocat:
            logout(request)
            messages.error(request, _("Your account has been blocked by a moderator, so you were logged out. To ask why, write to %(email)s.") % {
                "email": settings.COMPANY_INFO["email"],
            })
        return self.get_response(request)


class DateLipsaMiddleware:
    """Lab 9, task 5: an account the daily task flagged (taskuri.marcheaza_date_lipsa) gets the
    message on the first page it opens, whichever it is; the flag goes down at the same time, so
    a refresh or the next page doesn't show it again, until the task flags it once more (NZL days
    later). After AuthenticationMiddleware (request.user) and MessageMiddleware (messages).

    A page's own scripts asking for an update (X-Requested-With: fetch) aren't pages: they'd use
    the message up without anyone seeing it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        utilizator = getattr(request, "user", None)
        if (utilizator is not None and utilizator.is_authenticated and utilizator.date_lipsa_de_aratat
                and request.headers.get("X-Requested-With") != "fetch"):
            from .taskuri import date_importante_lipsa

            lipsa = date_importante_lipsa(utilizator)
            if lipsa:
                # one sentence for each number, not "it" or "them" put in its place: other languages
                # change more than one word. format_html: the {} are filled in with escaped values.
                messages.warning(request, format_html(
                    ngettext(
                        "Your account is still missing: {ce}. Add it on <a href=\"{adresa}\">Your details</a>, so checkout can fill it in for you.",
                        "Your account is still missing: {ce}. Add them on <a href=\"{adresa}\">Your details</a>, so checkout can fill them in for you.",
                        len(lipsa),
                    ), ce=", ".join(lipsa), adresa=reverse("instruments:date_cont"),
                ), extra_tags="date-lipsa")
            # update(): only this column, and without the user's own save() running
            User.objects.filter(pk=utilizator.pk).update(date_lipsa_de_aratat=False)
            utilizator.date_lipsa_de_aratat = False
        return self.get_response(request)


class LimbaMiddleware:
    """Lab 11, task 8: the page's language (docs/limbi.md). In this order:

    1. the cookie the footer's language buttons set (Django's set_language view, /i18n/setlang/);
    2. without one, the account's (User.limba): the last one it used the site in, on any browser;
    3. without an account, English, the site's own language.

    Django's LocaleMiddleware would also take the browser's language (Accept-Language), so a
    Romanian browser would get the pages in Romanian without asking. Here the language changes only
    when the visitor chooses it.

    The account remembers the choice, because its emails follow it, also those sent when no page
    is open. After AuthenticationMiddleware, which finds request.user.

    translation.override() sets the language for this request's thread, and puts the old one back
    after it: {% translate %}, gettext(), the dates' month names and the numbers' format follow it."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.limbi = dict(settings.LANGUAGES)

    def __call__(self, request):
        utilizator = request.user if request.user.is_authenticated else None
        limba = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "")
        if limba not in self.limbi:
            limba = utilizator.limba if utilizator else settings.LANGUAGE_CODE
        if utilizator and utilizator.limba != limba:
            # update(): only this column, and without the user's own save() running
            User.objects.filter(pk=utilizator.pk).update(limba=limba)
            utilizator.limba = limba
        with translation.override(limba):
            request.LANGUAGE_CODE = limba
            raspuns = self.get_response(request)
        raspuns.headers.setdefault("Content-Language", limba)
        patch_vary_headers(raspuns, ("Cookie",))  # the same address is in two languages, by cookie
        return raspuns
