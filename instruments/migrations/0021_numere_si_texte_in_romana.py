"""Fills in what 0020 added, for what's in the database already:

- a number for every order (RES- and eight random digits, like the new orders get: models.py);
- the Romanian texts of the sample data, where they're still empty. A new database gets them from
  date_exemplu/ instead. The sample instruments are known by their name and by how their English
  description starts, and the 50 generated ones (genereaza_inserturi.py) by the pattern of their
  sentences. Any other description, or one changed since, stays as it is: the Romanian pages show
  it in English until someone writes one in the admin.
"""
import random
import re

from django.db import migrations

# ---------- the orders' numbers ----------


def numeroteaza(apps, schema_editor):
    Order = apps.get_model("instruments", "Order")
    folosite = set(Order.objects.exclude(numar=None).values_list("numar", flat=True))
    alege = random.SystemRandom()  # the system's randomness, the kind used for passwords
    for pk in Order.objects.filter(numar=None).values_list("pk", flat=True):
        numar = None
        while numar is None or numar in folosite:
            numar = f"RES-{alege.randrange(10_000):04d}-{alege.randrange(10_000):04d}"
        folosite.add(numar)
        Order.objects.filter(pk=pk).update(numar=numar)


# ---------- the sample data in Romanian ----------

SERVICII = {
    "Basic setup": ("Reglaj de bază", "Corzi noi, curbura gâtului, înălțimea corzilor și intonația."),
    "Full setup": ("Reglaj complet", "Un reglaj de bază, plus lustruirea tastelor, verificarea pragului și curățarea electronicii."),
    "Fret level and polish": ("Nivelarea și lustruirea tastelor", "Nivelarea, rotunjirea și lustruirea tastelor."),
    "Electronics repair": ("Reparații electronice", "Potențiometre și comutatoare care pârâie, refacerea cablajului, schimbarea dozelor."),
    "Instrument rental": ("Închiriere de instrumente", "Un instrument pentru un concert sau o sesiune de înregistrări. Prețul este pe zi."),
}

DEPARTAMENTE = {
    "customer-service": "Relații cu clienții",
    "orders": "Comenzi",
    "workshop": "Atelier",
    "quality-assurance": "Controlul calității",
    "administration": "Administrație",
    "hiring": "Angajări",
}

TIPURI_MESAJ = {
    "reclamatie": "Reclamație",
    "intrebare": "Întrebare",
    "review": "Recenzie",
    "cerere": "Cerere",
    "programare": "Programare",
}

INREGISTRARI = {
    "Neck pickup, clean arpeggio": "Doza de la gât, arpegiu curat",
    "Bridge pickup, power chord": "Doza de la punte, power chord",
    "Fingerstyle bass line": "Linie de bas cântată cu degetele",
    "G major, strummed": "Sol major, pe toate corzile",
    "Two bars of a rock beat": "Două măsuri de ritm rock",
}

# the instrument's name: (how its English description starts, the Romanian one)
INSTRUMENTE = {
    "Fender Player II Stratocaster": (
        "Alder body, maple neck",
        "Corp din arin, gât din arțar și trei doze single-coil cu un selector în cinci poziții, pentru tonul luminos și "
        "cristalin de Stratocaster. Tremoloul cu două puncte de sprijin rămâne acordat dacă e folosit ușor, iar gâtul cu "
        "profil modern C se potrivește și mâinilor mici, și celor mari. O reglăm în atelierul nostru, cu corzi noi, "
        "înainte de livrare.",
    ),
    "Gibson Les Paul Standard 50s": (
        "Mahogany body with a figured",
        "Corp din mahon cu față din arțar flambat, două humbuckere și un gât gros și rotunjit, ca în anii 50. Un ton plin, "
        "cu sustain lung, pentru blues și rock, cu controalele clasice: două de volum și două de ton. Sosește în tocul ei "
        "rigid, verificată și cu intonația reglată.",
    ),
    "Gibson SG Standard": (
        "Cherry finish with light",
        "Finisaj cireș, cu urme ușoare de folosire pe margini și fără reparații. Două humbuckere și un gât subțire fac din "
        "ea una dintre cele mai ușoare și mai rapide chitări Gibson. Verificată și reglată în atelierul nostru: corzi noi, "
        "tija gâtului ajustată, potențiometre curățate.",
    ),
    "Yamaha FG800": (
        "Solid spruce top",
        "Față din molid masiv și corp dreadnought mare: un sunet acustic puternic și echilibrat, la un preț de începător. "
        "Gâtul subțire și corzile coborâte la reglajul nostru fac primele acorduri mai ușor de apăsat.",
    ),
    "Yamaha C40 II": (
        "Full-size classical guitar",
        "Chitară clasică de mărime întreagă, cu corzi de nailon, blânde cu degetele și potrivite pentru primele lecții. Are "
        "fața din molid și tastiera lată și plată, pentru tehnica clasică, și e destul de ușoară pentru o sesiune lungă de "
        "exersat.",
    ),
    "Fender Player II Precision Bass LH": (
        "Left-handed bass",
        "Chitară bas pentru stângaci, cu corp din arin, gât din arțar și doza split-coil care dă tonul rotund și puternic de "
        "Precision Bass. Controale pasive simple, unul de volum și unul de ton, și un gât comod, cu profil modern C.",
    ),
    "Yamaha TRBX304": (
        "Active electronics with EQ",
        "Electronică activă, cu egalizări presetate alese dintr-un singur buton, pentru slap, pană sau degete. Returnată o "
        "dată de un client, verificată complet și cu corzi noi, puse în atelierul nostru. Ușoară și bine echilibrată pe "
        "curea.",
    ),
    "Yamaha P-145": (
        "Compact 88-key digital piano",
        "Pian digital compact, cu 88 de clape cu greutate gradată și difuzoare încorporate. Ieșirea pentru căști, pentru "
        "exersat în liniște, îl face un prim pian bun pentru acasă și pentru lecții.",
    ),
    "Roland TD-07KV": (
        "Electronic drum kit with mesh",
        "Set de tobe electronice cu fețe din plasă la toba mică și la tomuri: silențios, sensibil și apropiat de senzația "
        "unui set acustic. Modulul are seturi încorporate și exerciții, și poate cânta împreună cu piesele de pe telefon.",
    ),
    "Pearl Export EXX five-piece kit": (
        "Five-piece acoustic drum kit",
        "Set de tobe acustice cu cinci piese, cu cazane din plop și mahon și cu hardware inclus: stative și pedală pentru "
        "toba mare. Un prim set complet, cu sunetul unuia adevărat, de scenă.",
    ),
}

# the words genereaza_inserturi.py puts in its sentences; a finish that isn't here keeps its name
FINISAJE = {"black": "negru", "natural": "natur", "cherry": "cireș", "walnut": "nuc", "vintage white": "alb vintage"}
MATERIALE = {
    "alder": "arin", "ash": "frasin", "basswood": "tei", "birch": "mesteacăn", "bronze": "bronz", "cedar": "cedru",
    "ebony": "abanos", "mahogany": "mahon", "maple": "arțar", "poplar": "plop", "rosewood": "palisandru",
    "spruce": "molid", "steel": "oțel", "walnut": "nuc",
}
PROPOZITII = re.compile(
    r"(?:New (?P<nou>.+?)(?: in (?P<finisaj>[a-z ]+))?, set up in our workshop before it ships\."
    r"|Second-hand (?P<folosit>.+) in good playing condition, checked and set up in our workshop\."
    r"|Refurbished (?P<reconditionat>.+): repaired and fully checked, with new strings and a fresh setup\.)"
    r"(?: Made with (?P<materiale>[a-z ,]+?)(?:, it weighs (?P<cu>[\d.]+) kg)?\.| It weighs (?P<greutate>[\d.]+) kg\.)?"
    r"(?P<stangaci> Built for left-handed players\.)?"
)


def descriere_generata(text):
    """The Romanian twin of a description genereaza_inserturi.py wrote, or "" for any other text."""
    p = PROPOZITII.fullmatch(text)
    if p is None:
        return ""
    if p["nou"]:
        finisaj = p["finisaj"] and FINISAJE.get(p["finisaj"], p["finisaj"].title())
        ro = f"Instrument nou: {p['nou']}" + (f", finisaj {finisaj}" if finisaj else "") + ". Îl reglăm în atelierul nostru înainte de livrare."
    elif p["folosit"]:
        ro = f"Instrument la mâna a doua: {p['folosit']}, în stare bună, verificat și reglat în atelierul nostru."
    else:
        ro = f"Instrument recondiționat: {p['reconditionat']}, reparat și verificat complet, cu corzi noi și un reglaj nou."
    if p["materiale"]:
        materiale = [MATERIALE.get(m, m) for m in re.split(r", | and ", p["materiale"])]
        ro += " Materiale: " + " și ".join(x for x in (", ".join(materiale[:-1]), materiale[-1]) if x) + "."
    greutate = p["cu"] or p["greutate"]
    if greutate:
        ro += f" Cântărește {greutate.replace('.', ',')} kg."
    if p["stangaci"]:
        ro += " Construit pentru stângaci."
    return ro


def in_romana(apps, schema_editor):
    model = lambda nume: apps.get_model("instruments", nume)  # the models as they are at this migration  # noqa: E731
    for nume, (nume_ro, descriere_ro) in SERVICII.items():
        model("Service").objects.filter(name=nume, name_ro="").update(name_ro=nume_ro)
        model("Service").objects.filter(name=nume, description_ro="").update(description_ro=descriere_ro)
    for slug, nume_ro in DEPARTAMENTE.items():
        model("Department").objects.filter(slug=slug, name_ro="").update(name_ro=nume_ro)
    for cod, nume_ro in TIPURI_MESAJ.items():
        model("MessageType").objects.filter(code=cod, name_ro="").update(name_ro=nume_ro)
    for titlu, titlu_ro in INREGISTRARI.items():
        model("Recording").objects.filter(title=titlu, title_ro="").update(title_ro=titlu_ro)

    Instrument = model("Instrument")
    for pk, nume, descriere in Instrument.objects.filter(description_ro="").values_list("pk", "name", "description"):
        inceput, ro = INSTRUMENTE.get(nume, ("", ""))
        if not inceput or not descriere.startswith(inceput):
            ro = descriere_generata(descriere)
        if ro:
            Instrument.objects.filter(pk=pk).update(description_ro=ro)


class Migration(migrations.Migration):
    dependencies = [("instruments", "0020_romana_si_numarul_comenzii")]
    # nothing to undo: going back to 0019 drops the columns
    operations = [
        migrations.RunPython(numeroteaza, migrations.RunPython.noop),
        migrations.RunPython(in_romana, migrations.RunPython.noop),
    ]
