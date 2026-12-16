"""The words the database keeps in English and the pages show in both languages (docs/limbi.md).

An instrument's tags and materials are lists of words ("beginner, stage"; "alder, maple"). They're
also what the filters send (?tag=beginner), so the database and the addresses keep one spelling, in
English, and only what's shown changes with the page's language: {{ tag|cuvant:"tag" }}
(templatetags/limba.py), or cuvant("beginner", "tag") in Python. A brand's country, and the credit
of the sample 3D models, the same. A word that isn't listed here is shown as it was typed.

To add one: write it in its list below, run makemessages, translate it in
locale/ro/LC_MESSAGES/django.po, run compilemessages (docs/limbi.md has the commands).

pgettext_lazy("tag", "active"): the first word is the context, which tells the translator (and the
.po file) that this "active" is a tag, not some other "active" on the site.
"""
from django.utils.translation import get_language, gettext, gettext_noop, ngettext, pgettext, pgettext_lazy

TAGURI = [
    pgettext_lazy("tag", "5-string"), pgettext_lazy("tag", "61 keys"), pgettext_lazy("tag", "88 keys"),
    pgettext_lazy("tag", "active"), pgettext_lazy("tag", "beginner"), pgettext_lazy("tag", "classical"),
    pgettext_lazy("tag", "compact"), pgettext_lazy("tag", "cymbal"), pgettext_lazy("tag", "dreadnought"),
    pgettext_lazy("tag", "electro-acoustic"), pgettext_lazy("tag", "electronic"), pgettext_lazy("tag", "five-piece"),
    pgettext_lazy("tag", "fretless"), pgettext_lazy("tag", "hardware included"), pgettext_lazy("tag", "hollow body"),
    pgettext_lazy("tag", "humbucker"), pgettext_lazy("tag", "lightweight"), pgettext_lazy("tag", "mesh heads"),
    pgettext_lazy("tag", "nylon strings"), pgettext_lazy("tag", "passive"), pgettext_lazy("tag", "portable"),
    pgettext_lazy("tag", "short scale"), pgettext_lazy("tag", "single-coil"), pgettext_lazy("tag", "solid top"),
    pgettext_lazy("tag", "stage"), pgettext_lazy("tag", "synth"), pgettext_lazy("tag", "travel"),
    pgettext_lazy("tag", "tremolo"), pgettext_lazy("tag", "vintage"), pgettext_lazy("tag", "weighted keys"),
    pgettext_lazy("tag", "workstation"),
]

MATERIALE = [
    pgettext_lazy("material", "alder"), pgettext_lazy("material", "ash"), pgettext_lazy("material", "basswood"),
    pgettext_lazy("material", "birch"), pgettext_lazy("material", "bronze"), pgettext_lazy("material", "cedar"),
    pgettext_lazy("material", "ebony"), pgettext_lazy("material", "mahogany"), pgettext_lazy("material", "maple"),
    pgettext_lazy("material", "meranti"), pgettext_lazy("material", "nato"), pgettext_lazy("material", "ovangkol"),
    pgettext_lazy("material", "pau ferro"), pgettext_lazy("material", "poplar"), pgettext_lazy("material", "rosewood"),
    pgettext_lazy("material", "spruce"), pgettext_lazy("material", "steel"), pgettext_lazy("material", "walnut"),
]

TARI = [
    pgettext_lazy("country", "Austria"), pgettext_lazy("country", "Canada"), pgettext_lazy("country", "China"),
    pgettext_lazy("country", "Czech Republic"), pgettext_lazy("country", "France"), pgettext_lazy("country", "Germany"),
    pgettext_lazy("country", "Indonesia"), pgettext_lazy("country", "Italy"), pgettext_lazy("country", "Japan"),
    pgettext_lazy("country", "Mexico"), pgettext_lazy("country", "Netherlands"), pgettext_lazy("country", "Romania"),
    pgettext_lazy("country", "South Korea"), pgettext_lazy("country", "Spain"), pgettext_lazy("country", "Sweden"),
    pgettext_lazy("country", "Turkey"), pgettext_lazy("country", "United Kingdom"), pgettext_lazy("country", "USA"),
]

# The contact form's kinds of message, in the plural ("at least 4 for requests and reviews"): English
# adds an s to the name in the MessageType table, Romanian has a form of its own for each.
TIPURI = [
    pgettext_lazy("plural", "appointments"), pgettext_lazy("plural", "complaints"), pgettext_lazy("plural", "questions"),
    pgettext_lazy("plural", "requests"), pgettext_lazy("plural", "reviews"),
]

# the sample 3D models' credit (management/commands/modele_si_poze.py writes it on them)
CREDIT_EXEMPLU = "a simplified stand-in made by Resonance, not this exact model"
pgettext_lazy("credit", "a simplified stand-in made by Resonance, not this exact model")

# The months and the days, for every date on the site. Django has them in Romanian already, but with
# capitals ("16 Decembrie"), and Romanian writes them without. The project's .po comes before
# Django's, so translating them again there is enough: {{ data|date:"j F Y" }} → 16 decembrie 2026.
LUNI = [
    gettext_noop("January"), gettext_noop("February"), gettext_noop("March"), gettext_noop("April"),
    gettext_noop("May"), gettext_noop("June"), gettext_noop("July"), gettext_noop("August"),
    gettext_noop("September"), gettext_noop("October"), gettext_noop("November"), gettext_noop("December"),
]
ZILE = [
    gettext_noop("Monday"), gettext_noop("Tuesday"), gettext_noop("Wednesday"), gettext_noop("Thursday"),
    gettext_noop("Friday"), gettext_noop("Saturday"), gettext_noop("Sunday"),
]


def cuvant(text, fel):
    """A tag ("tag"), a material ("material"), a country ("country") or a 3D model's credit ("credit")
    in the page's language; one that isn't in the lists above, as it is."""
    return pgettext(fel, text) if text else ""


def plural_tip(tip):
    """A kind of message in the plural: "requests", "cereri". One added later, not in the list above,
    is written in the singular in Romanian ("cerere"), from its own name_ro."""
    plural = tip.name.lower() + "s"
    tradus = cuvant(plural, "plural")
    return tip.nume_local.lower() if tradus == plural and get_language() == "ro" else tradus


def enumerare(cuvinte):
    """["a", "b", "c"] → "a, b and c" ("a, b și c")."""
    cuvinte = [str(c) for c in cuvinte]
    if len(cuvinte) < 2:
        return "".join(cuvinte)
    return gettext("%(primele)s and %(ultimul)s") % {"primele": ", ".join(cuvinte[:-1]), "ultimul": cuvinte[-1]}


def minute(numar):
    """ "20 minutes", inside another sentence: in Romanian, 5 minute, but 20 de minute."""
    return ngettext("%(numar)s minute", "%(numar)s minutes", numar) % {"numar": numar}
