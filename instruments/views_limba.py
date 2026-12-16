"""The texts of the site's scripts (static/js) in the page's language (docs/limbi.md).

The templates and the Python code are translated on the server, from locale/ro/LC_MESSAGES/django.po.
A script runs in the browser, which has no .po files: Django's JavaScriptCatalog sends it the
translations of its own texts (djangojs.po), as one more script, loaded before the others
(baza.html), that gives them gettext(), ngettext() and interpolate().
"""
from django.conf import settings
from django.http import Http404
from django.utils import translation
from django.utils.cache import patch_cache_control
from django.views.i18n import JavaScriptCatalog


class CatalogJs(JavaScriptCatalog):
    """/jsi18n/ro/. The language is in the address, not only in the cookie, so the browser can keep
    each one's copy; {% catalog_js %} adds ?v= and the date of the translations, so a new one is a
    new address (templatetags/versiune.py)."""

    packages = ["resonance"]  # not empty, so that Django asks get_paths() where to look

    def get(self, request, limba):
        if limba not in dict(settings.LANGUAGES):
            raise Http404(f"The site isn't in this language: {limba}")
        with translation.override(limba):
            raspuns = super().get(request)
        patch_cache_control(raspuns, max_age=30 * 24 * 3600)
        return raspuns

    def get_paths(self, packages):
        """Only the project's own translations, not the admin's scripts' too."""
        return settings.LOCALE_PATHS
