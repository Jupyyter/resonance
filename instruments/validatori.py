"""Validation functions shared by the forms in forms.py.

A validator is a function that receives a value and raises ValidationError if it doesn't like it.
A form field runs the ones in its validators=[...] list, in that order, after its own checks,
and only when the value isn't empty. Written once here, each is used on several fields.
"""
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

# A "word": letters and digits only. [^\W_] is "a word character, but not _", so any Unicode letter
# (ă, ș, é...) counts, and everything else (spaces, punctuation, _) separates words.
CUVANT = re.compile(r"[^\W_]+")
# Three or more words joined by dots without spaces, like site.example.com.
CUVINTE_CU_PUNCTE = re.compile(r"[^\W_]+(?:\.[^\W_]+){2,}")
EMAIL_TEMPORAR = ("guerillamail.com", "yopmail.com")


def cuvinte(text):
    """The words in a text, as defined above: "Hi, it's me!" → ["Hi", "it", "s", "me"]."""
    return CUVANT.findall(text)


# ---------- names and subjects ----------


def majuscula_si_litere(text):
    """Starts with a capital letter and has only letters, spaces and hyphens."""
    if not text[0].isupper():
        raise ValidationError(_("Start with a capital letter."), code="fara_majuscula")
    if not all(c.isalpha() or c in " -" for c in text):
        raise ValidationError(_("Use only letters, spaces and hyphens."), code="caractere_nepermise")


def majuscula_dupa_separator(text):
    """Every part after a space or a hyphen starts with a capital letter: Ana-Maria, not Ana-maria.
    The first part is majuscula_si_litere's job, so a name gets one error for it, not two."""
    for parte in re.split(r"[ -]+", text.strip(" -"))[1:]:
        if parte and not parte[0].isupper():
            raise ValidationError(
                _("Each part of the name starts with a capital letter, “%(parte)s” too."),
                code="parte_fara_majuscula",
                params={"parte": parte},
            )


# ---------- texts that mustn't carry links ----------


def fara_linkuri(text):
    """No word starting with http:// or https://, and no three words joined by dots (a.b.c)."""
    for bucata in text.split():
        if bucata.lower().startswith(("http://", "https://")):
            raise ValidationError(_("Links aren't allowed here."), code="link")
    if CUVINTE_CU_PUNCTE.search(text):
        raise ValidationError(
            _("Words joined by dots, like an address (shop.example.com), aren't allowed here."), code="adresa"
        )


def fara_strigat(text):
    """Not written all in capitals (more than 3 letters and none of them lowercase)."""
    litere = [c for c in text if c.isalpha()]
    if len(litere) > 3 and all(c.isupper() for c in litere):
        raise ValidationError(_("Please don't write it all in capitals."), code="majuscule")


# ---------- email, birth date, CNP ----------


def fara_email_temporar(email):
    domeniu = email.rsplit("@", 1)[-1].lower()
    if any(domeniu == d or domeniu.endswith("." + d) for d in EMAIL_TEMPORAR):
        raise ValidationError(_("Temporary email addresses can't receive our answer. Use your usual one."), code="temporar")


def varsta(nascut, azi=None):
    """(years, months) between a birth date and today, counting only months that have fully passed:
    someone 34 years, 8 months and 25 days old gets (34, 8)."""
    azi = azi or date.today()
    luni = (azi.year - nascut.year) * 12 + (azi.month - nascut.month)
    if azi.day < nascut.day:
        luni -= 1  # this month's birthday-day hasn't come yet
    return luni // 12, luni % 12


def major(nascut):
    """At least 18 years old. Uses varsta(), the same function that saves the sender's age."""
    if nascut > date.today():
        raise ValidationError(_("The birth date can't be in the future."), code="viitor")
    if varsta(nascut)[0] < 18:
        raise ValidationError(_("You need to be at least 18 to send us a message."), code="minor")


def data_din_cnp(cnp):
    """The birth date written in a CNP, or None if those digits aren't a real date.
    The first digit gives the century: 1 and 2 for 1900–1999, 5 and 6 for 2000–2099."""
    secol = 1900 if cnp[0] in "12" else 2000
    try:
        return date(secol + int(cnp[1:3]), int(cnp[3:5]), int(cnp[5:7]))
    except ValueError:
        return None


def cnp_valid(cnp):
    """13 digits, starting with 1, 2, 5 or 6, and the next 6 digits are a real date (YYMMDD)."""
    if not cnp.isdigit():
        raise ValidationError(_("A CNP has only digits."), code="cnp_cifre")
    if len(cnp) != 13:
        raise ValidationError(_("A CNP has exactly 13 digits; this one has %(n)s."), code="cnp_lungime", params={"n": len(cnp)})
    if cnp[0] not in "1256":
        raise ValidationError(_("A CNP starts with 1, 2, 5 or 6."), code="cnp_inceput")
    if data_din_cnp(cnp) is None:
        raise ValidationError(_("Digits 2 to 7 of a CNP are a birth date (YYMMDD), and these aren't a real date."), code="cnp_data")


# ---------- accounts and addresses (lab 6) ----------

# A Romanian number (0721 000 000) or one with + and the country code (+44 20 0000 0000).
# Used by the contact form and by the users' phone column.
telefon_valid = RegexValidator(
    r"^(\+[1-9][0-9 ]{7,17}|0[0-9 ]{9,12})$",
    gettext_lazy("Write the number as 0721 000 000, or with + and the country code."),
    code="telefon_invalid",
)

# The 41 counties, and Bucharest, which has the same standing
JUDETE = (
    "Alba", "Arad", "Argeș", "Bacău", "Bihor", "Bistrița-Năsăud", "Botoșani", "Brăila", "Brașov",
    "București", "Buzău", "Călărași", "Caraș-Severin", "Cluj", "Constanța", "Covasna", "Dâmbovița",
    "Dolj", "Galați", "Giurgiu", "Gorj", "Harghita", "Hunedoara", "Ialomița", "Iași", "Ilfov",
    "Maramureș", "Mehedinți", "Mureș", "Neamț", "Olt", "Prahova", "Sălaj", "Satu Mare", "Sibiu",
    "Suceava", "Teleorman", "Timiș", "Tulcea", "Vâlcea", "Vaslui", "Vrancea",
)


def fara_diacritice(text):
    """"Iași" → "iasi", and "Iaşi" (ş with a cedilla, from older keyboards) too: NFD splits each
    letter from its accent, and the accents (category Mn) are dropped."""
    descompus = unicodedata.normalize("NFD", text.strip())
    return "".join(c for c in descompus if unicodedata.category(c) != "Mn").casefold()


def e_romania(tara):
    return fara_diacritice(tara) == "romania"


def judet_roman(text):
    """The county named by text, written properly ("iasi" → "Iași"); an error if there's none."""
    cautat = fara_diacritice(text)
    if cautat in ("bucharest", "bucuresti"):
        return "București"
    for judet in JUDETE:
        if fara_diacritice(judet) == cautat:
            return judet
    raise ValidationError(
        _("“%(judet)s” isn't a Romanian county. Write it like Cluj, Iași or București."),
        code="judet_necunoscut",
        params={"judet": text},
    )


def strada_cu_numar(text):
    """A street address has the street's name and a number: Strada Rezonanței 7."""
    if not any(c.isalpha() for c in text):
        raise ValidationError(_("Write the street's name too, like Strada Rezonanței 7."), code="fara_nume_strada")
    if not any(c.isdigit() for c in text):
        raise ValidationError(_("Add the number too, like Strada Rezonanței 7."), code="fara_numar")


def data_nasterii_plauzibila(nascut):
    """Not in the future, and not before 1900."""
    if nascut > date.today():
        raise ValidationError(_("That date is in the future."), code="in_viitor")
    if nascut.year < 1900:
        raise ValidationError(_("Check the year: it's before 1900."), code="prea_vechi")


# ---------- 3D models (the Instrument's model_3d field) ----------

MARIME_MAXIMA_MODEL = 20 * 1024 * 1024  # 20 MB: past that, the product page takes too long to load


def model_glb(fisier):
    """A real glTF binary file (.glb), and not too big.

    The extension alone proves nothing: anyone can rename a file. Every .glb starts with the
    4 bytes "glTF", then its version as a number: 2 for every glTF made today.
    """
    if getattr(fisier, "_committed", True):
        # already saved earlier and checked then; _committed is False only for a new upload
        return
    if fisier.size > MARIME_MAXIMA_MODEL:
        raise ValidationError(
            _("This model is %(mb).0f MB; the most a product page can load quickly is 20 MB. "
              "docs/model3d.md says how to make a model smaller."),
            params={"mb": fisier.size / 1024 / 1024},
        )
    fisier.seek(0)
    antet = fisier.read(8)
    fisier.seek(0)  # back to the start, so saving it copies the whole file
    if antet[:4] != b"glTF" or int.from_bytes(antet[4:8], "little") != 2:
        raise ValidationError(
            _("This isn't a glTF 2 binary file (.glb). Export the model as .glb (glTF binary) and upload that.")
        )


def finisaje_glb(fisier):
    """The finishes stored in a .glb, in order: the names in its KHR_materials_variants list.
    [] for a model with a single look, or a file that can't be read.
    fisier: the model_3d field of an instrument, or the path of a file on disk."""
    try:
        if isinstance(fisier, (str, Path)):
            with open(fisier, "rb") as f:
                return _finisaje(f)
        if getattr(fisier, "_committed", True):  # saved already: read it from storage, then close it
            with fisier.storage.open(fisier.name, "rb") as f:
                return _finisaje(f)
        try:  # a new upload, not saved yet: read it, then rewind it, so saving copies all of it
            return _finisaje(fisier)
        finally:
            fisier.seek(0)
    except (OSError, ValueError, AttributeError):
        return []


def _finisaje(f):
    """After the 12-byte header comes the JSON part: its length (4 bytes), its type "JSON" (4 bytes),
    then the text. Only that part is read, never the points and triangles after it."""
    f.seek(12)
    lungime = int.from_bytes(f.read(4), "little")
    if f.read(4) != b"JSON":
        return []
    gltf = json.loads(f.read(lungime))
    variante = gltf.get("extensions", {}).get("KHR_materials_variants", {}).get("variants", [])
    return [v["name"] for v in variante if isinstance(v, dict) and "name" in v]


# ---------- Refunds by bank transfer ----------


def iban_curat(text):
    """An IBAN as banks store it: no spaces, capital letters. "ro49 aaaa 1b31..." → "RO49AAAA1B31..."."""
    return re.sub(r"\s+", "", text or "").upper()


def iban_valid(text):
    """An IBAN, checked the way banks check it: the country, the length (24 for Romania), and the
    two check digits. Move the first four characters to the end, turn each letter into a number
    (A=10 ... Z=35), and the whole number divided by 97 leaves 1. A typo almost never passes."""
    iban = iban_curat(text)
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", iban):
        raise ValidationError(_("Write the IBAN as it is on your bank statement, like RO49 AAAA 1B31 0075 9384 0000."), code="iban_forma")
    if iban.startswith("RO") and len(iban) != 24:
        raise ValidationError(_("A Romanian IBAN has 24 characters; this one has %(n)s."), code="iban_lungime", params={"n": len(iban)})
    if not 15 <= len(iban) <= 34:
        raise ValidationError(_("An IBAN has between 15 and 34 characters; this one has %(n)s."), code="iban_lungime", params={"n": len(iban)})
    cifre = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4])
    if int(cifre) % 97 != 1:
        raise ValidationError(_("This IBAN has a typo somewhere: its check digits don't match. Copy it from your bank's app."), code="iban_control")


# ---------- Order numbers ----------

PREFIX_COMANDA = "RES"  # the first letters of every order's number: RES-4831-7059 (models.numar_de_comanda)


def numar_comanda_curat(text):
    """An order's number the way it's stored, RES-4831-7059, however it was typed: "res 4831 7059",
    "48317059"... An error when it can't be one, so a digit left out is noticed while typing it."""
    cifre = re.sub(r"\D", "", text or "")
    if len(cifre) != 8:
        raise ValidationError(
            _("An order number has 8 digits, like RES-4831-7059; this one has %(n)s."),
            code="numar_comanda", params={"n": len(cifre)},
        )
    return f"{PREFIX_COMANDA}-{cifre[:4]}-{cifre[4:]}"
