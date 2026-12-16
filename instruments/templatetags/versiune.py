"""{% static_v "css/site.css" %}: like {% static %}, plus ?v= and the time the file last changed.

Browsers keep CSS and JavaScript files for a while instead of asking for them again. After a change,
a page could then be drawn with the old styles or scripts, which no longer fit it (a window drawn
as part of the page, a button that loads another page). A new ?v= is a new address, so the browser
loads the new file. A template loads it with {% load versiune %}.

{% catalog_js %} does the same for the scripts' texts in the page's language (views_limba.py).
"""
import os
from pathlib import Path

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.urls import reverse
from django.utils.translation import get_language

register = template.Library()


@register.simple_tag
def static_v(cale):
    adresa = static(cale)
    fisier = finders.find(cale)
    return f"{adresa}?v={int(os.path.getmtime(fisier))}" if fisier else adresa


@register.simple_tag
def catalog_js():
    """/jsi18n/ro/?v= and the time the scripts' translations were last compiled (0 for English, which has none)."""
    limba = get_language()
    fisier = Path(settings.LOCALE_PATHS[0]) / limba / "LC_MESSAGES" / "djangojs.mo"
    versiune = int(fisier.stat().st_mtime) if fisier.exists() else 0
    return f"{reverse('catalog_js', args=[limba])}?v={versiune}"
