"""{% load conectare %}: which "Sign in with ..." buttons to show."""
import re
from pathlib import Path

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders

from ..conturi_externe import furnizori_activi

register = template.Library()


@register.simple_tag
def conectari_active():
    """{% conectari_active as active %}: the providers whose keys are in .env, e.g. ["google", "github"]."""
    return furnizori_activi()


@register.simple_tag
def g_google():
    """{% g_google as g %}: what static/imagini/google-g.svg is, so the button can show it right.

    "lipsa": not added yet (docs/google.md); the button shows without it.
    "simplu": the "G" on its own, filling its file; shown as it is, in the logo's square.
    "buton": Google's round icon-only button (the "G" in the middle of a white circle with a grey
        outline). Those files are 40 units square, with the "G" in the middle 20. The file is
        shown twice the logo's size and only its middle is seen: the "G", unchanged, without the
        circle. Told apart by that size (a viewBox, or width and height, of 40 by 40), whatever
        the circle is drawn with (<circle>, <rect> or <path>).
    """
    cale = finders.find("imagini/google-g.svg")
    if not cale:
        return "lipsa"
    try:
        text = Path(cale).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "lipsa"
    return "buton" if _marime_svg(text) == (40.0, 40.0) else "simplu"


def _marime_svg(text):
    """The (width, height) of an SVG file's drawing: its viewBox, or else its width and height."""
    radacina = re.search(r"<svg\b[^>]*>", text, flags=re.I)
    if not radacina:
        return None

    def atribut(nume):
        gasit = re.search(rf'\s{nume}\s*=\s*["\']([^"\']*)["\']', radacina.group(0), flags=re.I)
        return gasit.group(1).strip() if gasit else ""

    cutie = atribut("viewBox").replace(",", " ").split()
    latime, inaltime = (cutie[2], cutie[3]) if len(cutie) == 4 else (atribut("width"), atribut("height"))
    try:
        return float(latime.removesuffix("px")), float(inaltime.removesuffix("px"))
    except ValueError:
        return None


@register.simple_tag
def in_dezvoltare():
    """{% in_dezvoltare as dezvoltare %}: DEBUG is on, so notes meant only for the developer can show."""
    return settings.DEBUG
