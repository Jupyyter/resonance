"""{% static_v "css/site.css" %}: like {% static %}, plus ?v= and the time the file last changed.

Browsers keep CSS and JavaScript files for a while instead of asking for them again. After a change,
a page could then be drawn with the old styles or scripts, which no longer fit it (a window drawn
as part of the page, a button that loads another page). A new ?v= is a new address, so the browser
loads the new file. A template loads it with {% load versiune %}.
"""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def static_v(cale):
    adresa = static(cale)
    fisier = finders.find(cale)
    return f"{adresa}?v={int(os.path.getmtime(fisier))}" if fisier else adresa
