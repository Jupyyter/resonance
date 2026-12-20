"""Which sample 3D model, finish and pictures an instrument gets.

Plain Python, with nothing from Django in it: python manage.py modele_si_poze gives the samples
out by these rules, and date_exemplu/genereaza_poze.py reads the same rules to know which
pictures the sample catalogue needs.

The model: by words in the instrument's name (a snare, a cymbal, a Les Paul...), otherwise by its
category. Left-handed instruments get the mirrored model, where there is one. The finish: the
one named in the instrument's name or description, like "Fender Player Mustang, Ocean Blue", if
the model has it; otherwise the model's first one (drum kits get one picked from their name, so
they don't all look alike).
"""
import re
import zlib

# For each category: its usual model, then (words in the name, another model) rules. The first
# rule with a word in the instrument's name wins. Names are compared in lowercase.
REGULI = {
    "Electric guitars": ("chitara-electrica", [
        (("les paul", "single cut", "singlecut"), "chitara-electrica-singlecut"),
        (("telecaster", "esquire"), "chitara-electrica-t"),
        ((" sg", "revstar"), "chitara-electrica-sg"),  # Gibson SG Standard, Yamaha Revstar RSE20
    ]),
    "Acoustic guitars": ("chitara-acustica", [
        (("classical", "nylon", "c40", "cg1"), "chitara-clasica"),  # Yamaha C40 II, CG192S
    ]),
    "Basses": ("chitara-bas", [
        (("trbx", "ibanez sr", "thunderbird", "5-string", "bass v"), "chitara-bas-modern"),  # Yamaha TRBX304, Ibanez SR300E
    ]),
    "Keyboards and synthesizers": ("sintetizator", [
        (("piano", "p-", "rd-", "cp"), "pian-digital"),  # P-145, FP-30X, RD-88, CP73
    ]),
    "Drums and percussion": ("set-tobe", [
        (("snare",), "toba-mica"),
        (("hi-hat", "hihat"), "hi-hat"),
        (("crash", "ride", "splash", "china", "cymbal"), "cinel"),
        (("spd", "octapad", "sampling pad", "sample pad"), "pad"),
        (("td-", "dtx", "electronic", "e-kit"), "set-tobe-electronice"),
    ]),
}
VARIATE = ("set-tobe", "toba-mica")  # with no finish in their text, these get one picked by name

# The other views a sample picture can come in, in the gallery's order, each with its caption in
# English and Romanian. genereaza_poze.py says how each model is looked at in each of them.
VEDERI = {
    "fata": ("Front", "Față"),
    "corp": ("Body", "Corp"),
    "cap": ("Headstock", "Cap"),
    "spate": ("Back", "Spate"),
    "lateral": ("From the side", "Din lateral"),
    "sus": ("From above", "De sus"),
    "detaliu": ("Close-up", "De aproape"),
}


def nume_poza(model, finisaj, vedere=""):
    """The picture's file name, as genereaza_poze.py writes it: chitara-bas-ocean-blue.webp, and
    chitara-bas-ocean-blue--cap.webp for its headstock."""
    nume = f"{model}-{finisaj.lower().replace(' ', '-')}" if finisaj else model
    return f"{nume}--{vedere}.webp" if vedere else f"{nume}.webp"


def alege(nume, descriere, categorie, stangaci, modele):
    """(model, finish) for an instrument, or None when no rule covers its category. `modele`: the
    sample models there are, each with the finishes its file holds: {"chitara-bas": ["Sunburst", ...]}.
    The finish is None for a model with a single look."""
    regula = REGULI.get(categorie)
    if regula is None:
        return None
    model, alte_reguli = regula
    cu_litere_mici = nume.lower()
    for cuvinte, altul in alte_reguli:
        if any(cuvant in cu_litere_mici for cuvant in cuvinte):
            model = altul
            break
    if stangaci and f"{model}-stangaci" in modele:
        model += "-stangaci"

    finisaje = modele.get(model)
    if finisaje is None:
        return None
    if not finisaje:
        return model, None
    # longest names first, so "Candy Apple Red" is found before a shorter name inside it
    for text in (nume, descriere):
        for finisaj in sorted(finisaje, key=len, reverse=True):
            if re.search(rf"\b{re.escape(finisaj)}\b", text, re.IGNORECASE):
                return model, finisaj
    if model in VARIATE:
        # crc32 gives the same number for the same name every time (Python's hash() doesn't)
        return model, finisaje[zlib.crc32(nume.encode()) % len(finisaje)]
    return model, finisaje[0]
