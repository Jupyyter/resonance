"""The site's forms (lab 5): the instrument filters, the contact form, and adding an instrument.

A form class lists its fields; each field turns what the browser sent (always text) into a Python
value and checks it. form.is_valid() runs, in order: each field's own checks and validators=[...],
then the form's clean_<field>() methods, then clean() for checks that need several fields.
Every error lands in form.errors, which the templates show next to the field.
"""
import re
import secrets
import unicodedata
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.conf import settings
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.core import signing
from django.template.loader import render_to_string
from django.utils.html import format_html

from . import emailuri

from .models import (
    Address,
    Brand,
    Category,
    Department,
    Distributor,
    Instrument,
    MessageType,
    Order,
    Profile,
    Promotie,
    Service,
    User,
)
from .validatori import (
    cnp_valid,
    cuvinte,
    data_din_cnp,
    data_nasterii_plauzibila,
    e_romania,
    fara_email_temporar,
    fara_linkuri,
    fara_strigat,
    iban_curat,
    iban_valid,
    judet_roman,
    major,
    majuscula_dupa_separator,
    majuscula_si_litere,
    strada_cu_numar,
    telefon_valid,
)

# =====================================================================================
# What the site already knows: fields filled in from the account, and locked
# =====================================================================================

def din_cont(form, valori):
    """Fills fields in with what the logged-in account already has, and locks them: the box shows
    the value and can't be typed in; a pencil at its end opens "Your details", where the value
    changes for the whole account (camp.html). Django ignores what the browser sends for a
    disabled field and keeps this value, so editing the page can't change it either.

    valori: {field: (value, the field of "Your details" it comes from)}. An empty value leaves the
    field as it was. A value this form would refuse (an old phone in another format, a family name
    too long for the contact form) is filled in but left open, so it can be put right here.
    Returns the names of the fields it locked."""
    blocate = set()
    for nume, (valoare, camp_cont) in valori.items():
        if valoare in (None, ""):
            continue
        camp = form.fields[nume]
        camp.initial = valoare
        if _trece(form, nume, valoare):
            camp.disabled = True
            camp.camp_cont = camp_cont  # the pencil goes to #id_<camp_cont> on "Your details"
            blocate.add(nume)
    return blocate


def _trece(form, nume, valoare):
    """True if the field, with its own checks and the form's clean_<field>(), would take the value."""
    camp = form.fields[nume]
    try:
        curat = camp.clean(valoare)
        verificare = getattr(form, f"clean_{nume}", None)
        if verificare is not None:
            # clean_<field>() reads the value from cleaned_data, which is_valid() fills in later
            form.cleaned_data = {nume: curat}
            try:
                verificare()
            finally:
                del form.cleaned_data
    except forms.ValidationError:
        return False
    return True


# =====================================================================================
# Task 2: the filters on /produse and the category pages
# =====================================================================================

SORTARI = [("name", "Name"), ("price", "Price"), ("date", "Date added"), ("stock", "Stock")]
PER_PAGINA = [6, 12, 18, 24]  # each divides by 1, 2 and 3, so every row of the grid is full
COLOANE = [1, 2, 3]


class FiltruInstrumenteForm(forms.Form):
    """A filter for every column of the instruments table. Every field is optional: left empty,
    it doesn't filter, so the empty form shows every instrument.

    The field names are the names in the address (?nume=strat&pret_max=5000), so a filtered list
    can be bookmarked or shared, and the older parameters (tag, by, sort, page) keep working.
    """

    nume = forms.CharField(
        label="Name",
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Stratocaster"}),
        error_messages={"max_length": "Keep the name under 60 characters."},
    )
    descriere = forms.CharField(
        label="Description mentions",
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "maple"}),
        error_messages={"max_length": "Keep it under 60 characters."},
    )
    pret_min = forms.DecimalField(
        label="Price from",
        required=False,
        min_value=0,
        max_digits=9,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "1", "placeholder": "from (0)"}),
        error_messages={
            "min_value": "Prices start at 0.",
            "invalid": "Write the price as a number, like 1500.",
            "max_digits": "That's more than any instrument costs.",
            "max_whole_digits": "That's more than any instrument costs.",
            "max_decimal_places": "Bani go to 2 decimals at most.",
        },
    )
    pret_max = forms.DecimalField(
        label="Price to",
        required=False,
        min_value=0,
        max_digits=9,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "1", "placeholder": "to (any)"}),
        error_messages={
            "min_value": "Prices start at 0.",
            "invalid": "Write the price as a number, like 5000.",
            "max_digits": "That's more than any instrument costs.",
            "max_whole_digits": "That's more than any instrument costs.",
            "max_decimal_places": "Bani go to 2 decimals at most.",
        },
    )
    # to_field_name="name": the address says ?categorie=Basses, not ?categorie=3
    categorie = forms.ModelChoiceField(
        label="Category",
        queryset=Category.objects.order_by("display_order", "name"),
        to_field_name="name",
        required=False,
        empty_label="All categories",
        error_messages={"invalid_choice": "There's no such category."},
    )
    brand = forms.ModelChoiceField(
        label="Brand",
        queryset=Brand.objects.all(),
        to_field_name="name",
        required=False,
        empty_label="Any brand",
        error_messages={"invalid_choice": "There's no such brand in the shop."},
    )
    distribuitor = forms.ModelChoiceField(
        label="Supplied by",
        queryset=Distributor.objects.all(),
        to_field_name="name",
        required=False,
        empty_label="Any supplier",
        error_messages={"invalid_choice": "There's no such supplier."},
    )
    serviciu = forms.ModelChoiceField(
        label="Offers the service",
        queryset=Service.objects.all(),
        to_field_name="name",
        required=False,
        empty_label="Any service",
        error_messages={"invalid_choice": "There's no such service."},
    )
    stare = forms.ChoiceField(
        label="Condition",
        required=False,
        choices=[("", "Any condition"), *Instrument.Condition.choices],
        error_messages={"invalid_choice": "Condition is new, used or refurbished."},
    )
    stoc = forms.ChoiceField(
        label="Stock",
        required=False,
        choices=[("", "Any"), ("disponibil", "In stock"), ("limitat", "Only a few left"), ("epuizat", "Sold out")],
        error_messages={"invalid_choice": "Pick one of the stock options."},
    )
    stangaci = forms.ChoiceField(
        label="Left-handed",
        required=False,
        choices=[("", "Either"), ("da", "Left-handed only"), ("nu", "Right-handed only")],
        error_messages={"invalid_choice": "Pick left-handed, right-handed or either."},
    )
    greutate_max = forms.FloatField(
        label="Weighs at most (kg)",
        required=False,
        min_value=0.5,
        max_value=200,
        widget=forms.NumberInput(attrs={"step": "0.5", "placeholder": "any"}),
        error_messages={
            "min_value": "No instrument weighs under half a kilogram.",
            "max_value": "Our heaviest instruments weigh well under 200 kg.",
            "invalid": "Write the weight as a number, like 4.5.",
        },
    )
    material = forms.ChoiceField(
        label="Made of",
        required=False,
        error_messages={"invalid_choice": "None of these instruments is made of %(value)s."},
    )
    adaugat_de_la = forms.DateField(
        label="Added from",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        error_messages={"invalid": "Pick a date from the calendar."},
    )
    adaugat_pana_la = forms.DateField(
        label="Added until",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        error_messages={"invalid": "Pick a date from the calendar."},
    )
    cu_imagine = forms.BooleanField(label="Only with a photo", required=False)
    # the 3D model's three columns: whether there is one, its finish, and who made it
    cu_model_3d = forms.BooleanField(label="Only with a 3D model", required=False)
    finisaj_3d = forms.ChoiceField(
        label="3D model finish",
        required=False,
        error_messages={"invalid_choice": "No 3D model on this page comes in %(value)s."},
    )
    credit_3d = forms.CharField(
        label="3D model credit",
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "CC BY"}),
        error_messages={"max_length": "Keep it under 60 characters."},
    )
    tag = forms.MultipleChoiceField(
        label="Tags",
        required=False,
        widget=forms.CheckboxSelectMultiple,
        error_messages={"invalid_choice": "No instrument on this page is tagged %(value)s."},
    )
    by = forms.ChoiceField(
        label="Sort by",
        required=False,
        choices=[("", "Newest first"), *SORTARI],
        error_messages={"invalid_choice": "Instruments sort by name, price, date added or stock, not by %(value)s."},
    )
    sort = forms.ChoiceField(
        label="Order",
        required=False,
        choices=[("a", "Ascending"), ("d", "Descending")],
        error_messages={"invalid_choice": "The order is a (ascending) or d (descending), not %(value)s."},
    )
    per_pagina = forms.TypedChoiceField(
        label="Per page",
        required=False,
        coerce=int,
        empty_value=None,
        choices=[(n, str(n)) for n in PER_PAGINA],
        error_messages={"invalid_choice": "A page shows 6, 12, 18 or 24 instruments."},
    )
    coloane = forms.TypedChoiceField(
        label="Columns",
        required=False,
        coerce=int,
        empty_value=None,
        choices=[(n, str(n)) for n in COLOANE],
        error_messages={"invalid_choice": "The grid has 1, 2 or 3 columns."},
    )

    def __init__(self, *args, categorie=None, taguri=(), materiale=(), finisaje=(), **kwargs):
        kwargs.setdefault("label_suffix", "")  # labels without a ":" at the end
        super().__init__(*args, **kwargs)
        self.categorie = categorie
        # choices that depend on the page: its own tags, materials and 3D model finishes
        self.fields["tag"].choices = [(t, t) for t in taguri]
        self.fields["material"].choices = [("", "Any material"), *((m, m) for m in materiale)]
        self.fields["finisaj_3d"].choices = [("", "Any finish"), *((f, f) for f in finisaje)]
        self.fields["per_pagina"].initial = settings.PROD_PER_PAG
        self.fields["coloane"].initial = 3
        if categorie:
            # On a category page the category is fixed: a hidden, read-only field set to it.
            # The view still checks what comes back, in case someone edits it in the browser.
            camp = self.fields["categorie"]
            camp.widget = forms.HiddenInput(attrs={"readonly": True})
            camp.initial = categorie.name

    def clean_nume(self):
        nume = self.cleaned_data["nume"].strip()
        if nume and len(nume) < 2:
            raise forms.ValidationError("Type at least 2 letters of the name.", code="prea_scurt")
        return nume

    def clean_descriere(self):
        text = self.cleaned_data["descriere"].strip()
        if text and not cuvinte(text):
            raise forms.ValidationError("Type a word to look for, not only punctuation.", code="fara_cuvinte")
        return text

    def clean_credit_3d(self):
        text = self.cleaned_data["credit_3d"].strip()
        if text and not cuvinte(text):
            raise forms.ValidationError("Type a name or a licence, not only punctuation.", code="fara_cuvinte")
        return text

    def clean_adaugat_de_la(self):
        zi = self.cleaned_data["adaugat_de_la"]
        if zi and zi > date.today():
            raise forms.ValidationError("No instrument was added in the future: pick today or earlier.", code="viitor")
        return zi

    def clean(self):
        date_ = super().clean()
        pret_min, pret_max = date_.get("pret_min"), date_.get("pret_max")
        if pret_min is not None and pret_max is not None and pret_min > pret_max:
            self.add_error("pret_max", "The highest price can't be lower than the lowest one.")
        de_la, pana_la = date_.get("adaugat_de_la"), date_.get("adaugat_pana_la")
        if de_la and pana_la and de_la > pana_la:
            self.add_error("adaugat_pana_la", "This date comes before the first one: swap them.")
        return date_


# =====================================================================================
# Task 3: the contact form
# =====================================================================================

NESELECTAT = "neselectat"
COD_SARE = "resonance.contact.cod"  # "salt": codes signed for this form are useless anywhere else
COD_VALABIL = timedelta(hours=3)


def genereaza_cod():
    """The request code: 8 random hex characters, signed together with the current time.

    django.core.signing adds the time and an HMAC-SHA256 signature made with SECRET_KEY:
    "3fa9c2e1:1vZ1aB:Wq...". Nobody without the key can make a code that passes verifica_cod(),
    and a code expires after COD_VALABIL, so old or invented requests are rejected.
    """
    return signing.TimestampSigner(salt=COD_SARE).sign(secrets.token_hex(4))


def verifica_cod(cod):
    """The random part of a valid code; raises ValidationError for an invented or expired one."""
    try:
        aleator = signing.TimestampSigner(salt=COD_SARE).unsign(cod, max_age=COD_VALABIL)
    except signing.SignatureExpired:
        raise forms.ValidationError("This form was opened too long ago. Reload the page and send it again.", code="expirat")
    except signing.BadSignature:
        raise forms.ValidationError("This request code wasn't made by our site.", code="cod_invalid")
    if not re.fullmatch(r"[0-9a-f]{8}", aleator):
        raise forms.ValidationError("This request code wasn't made by our site.", code="cod_invalid")
    return aleator


def semnat(text, nume):
    """True if the text's last words are the name's words, in any case: "... Thank you, Pop." is
    signed by Pop. Words as the lab counts them: runs of letters and digits."""
    cuvinte_nume = [c.casefold() for c in cuvinte(nume)]
    ultimele = [c.casefold() for c in cuvinte(text)[-len(cuvinte_nume):]] if cuvinte_nume else []
    return bool(cuvinte_nume) and ultimele == cuvinte_nume


def eticheta_zile():
    """The label of the days field, from the message types table: what it says is what's checked."""
    pe_minim = {}
    for tip in MessageType.objects.order_by("-min_days", "name"):
        pe_minim.setdefault(tip.min_days, []).append(tip.name.lower() + "s")
    parti = [f"at least {zile} for {' and '.join(nume)}" for zile, nume in pe_minim.items()]
    return "Days you can wait for an answer: " + "; ".join(parti) + ". At most 30."


class ContactForm(forms.Form):
    """The contact form. Nothing is saved to the database: a valid message becomes a JSON file
    in Mesaje_nerezolvate/<department>/ (see contact.py)."""

    required_css_class = "camp-obligatoriu"

    nume = forms.CharField(
        label="Family name",
        max_length=10,
        validators=[majuscula_si_litere, majuscula_dupa_separator],
        error_messages={"required": "Tell us your family name.", "max_length": "The family name fits in 10 characters here."},
    )
    prenume = forms.CharField(
        label="Given names",
        required=False,
        max_length=30,
        validators=[majuscula_si_litere, majuscula_dupa_separator],  # validators don't run on an empty field
        help_text="Separate several given names with a space or a hyphen: Ana Maria or Ana-Maria.",
        error_messages={"max_length": "Given names fit in 30 characters here."},
    )
    cnp = forms.CharField(
        label="CNP",
        required=False,
        max_length=13,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
        help_text="Optional. Your personal numeric code, 13 digits.",
        error_messages={"max_length": "A CNP has exactly 13 digits."},
    )
    data_nasterii = forms.DateField(
        label="Date of birth",
        widget=forms.DateInput(attrs={"type": "date"}),  # the browser's calendar
        validators=[major],
        error_messages={"required": "Tell us your date of birth.", "invalid": "Pick the date from the calendar."},
    )
    email = forms.EmailField(
        label="Email",
        validators=[fara_email_temporar],
        error_messages={"required": "We need an email address to answer you.", "invalid": "This isn't a valid email address."},
    )
    confirmare_email = forms.EmailField(
        label="Email again",
        error_messages={"required": "Type your email address a second time.", "invalid": "This isn't a valid email address."},
    )
    telefon = forms.CharField(
        label="Phone",
        required=False,
        max_length=20,
        help_text="Optional. Romanian numbers as 0721 000 000; others with the country code: +44 20 0000 0000.",
        validators=[telefon_valid],
        error_messages={"max_length": "A phone number fits in 20 characters."},
    )
    tip_mesaj = forms.ChoiceField(
        label="Kind of message",
        initial=NESELECTAT,
        error_messages={"invalid_choice": "Pick a kind of message from the list."},
    )
    departament = forms.ChoiceField(
        label="Send it to",
        initial=NESELECTAT,
        error_messages={"invalid_choice": "Pick a department from the list."},
    )
    subiect = forms.CharField(
        label="Subject",
        max_length=100,
        validators=[majuscula_si_litere, fara_linkuri],
        error_messages={"required": "Give your message a subject.", "max_length": "Keep the subject under 100 characters."},
    )
    minim_zile_asteptare = forms.IntegerField(
        min_value=1,
        max_value=30,
        error_messages={
            "required": "Tell us how many days you can wait for an answer.",
            "invalid": "Write a whole number of days.",
            "min_value": "Wait at least 1 day.",
            "max_value": "We answer within 30 days, so choose 30 at most.",
        },
    )
    mesaj = forms.CharField(
        # the label asks for the signature, which clean() checks
        label="Your message, signed with your family name at the end",
        widget=forms.Textarea(attrs={"rows": 7}),
        validators=[fara_linkuri],
        error_messages={"required": "Write your message."},
    )
    imagine1 = forms.ImageField(label="Image", required=False, error_messages={"invalid_image": "This file isn't an image we can open."})
    imagine2 = forms.ImageField(label="Second image", required=False, error_messages={"invalid_image": "This file isn't an image we can open."})
    imagine3 = forms.ImageField(label="Third image", required=False, error_messages={"invalid_image": "This file isn't an image we can open."})
    gdpr = forms.BooleanField(
        label="I agree that Resonance stores these details to answer my message.",
        error_messages={"required": "We can only answer if you agree that we store your details."},
    )
    cod_cerere = forms.CharField(widget=forms.HiddenInput, error_messages={"required": "This form is missing its request code. Reload the page."})

    def __init__(self, *args, utilizator=None, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        # The choices come from the database, so a new message type or department appears by itself.
        self.tipuri = {t.code: t for t in MessageType.objects.prefetch_related("departments")}
        self.fields["tip_mesaj"].choices = [(NESELECTAT, "Not selected"), *((c, t.name) for c, t in self.tipuri.items())]
        self.fields["departament"].choices = [(NESELECTAT, "Not selected"), *Department.objects.values_list("slug", "name")]
        self.fields["minim_zile_asteptare"].label = eticheta_zile()
        if utilizator is not None and utilizator.is_authenticated:
            self._din_cont(utilizator)

    def _din_cont(self, utilizator):
        """Logged in: the names, the email, the phone and the date of birth the account has are
        filled in and locked (din_cont)."""
        profil = Profile.objects.filter(user=utilizator).first()
        blocate = din_cont(self, {
            "nume": (utilizator.last_name, "last_name"),
            "prenume": (utilizator.first_name, "first_name"),
            "email": (utilizator.email, "email"),
            "telefon": (utilizator.phone, "phone"),
            "data_nasterii": (profil.date_of_birth if profil else None, "date_of_birth"),
        })
        # the second email box only repeats the first: locked with it, or open with it
        if "email" in blocate:
            din_cont(self, {"confirmare_email": (utilizator.email, "email")})

    def departamente_pe_tip(self):
        """{type code: [[slug, name], ...]}: the page sends it to the JavaScript that filters the
        departments list as the kind of message changes."""
        return {c: [[d.slug, d.name] for d in t.departments.all()] for c, t in self.tipuri.items()}

    # ---- one field at a time ----

    def clean_cnp(self):
        cnp = self.cleaned_data["cnp"].strip()
        if cnp:
            cnp_valid(cnp)
        return cnp

    def clean_email(self):
        return self.cleaned_data["email"].lower()

    def clean_confirmare_email(self):
        return self.cleaned_data["confirmare_email"].lower()

    def clean_tip_mesaj(self):
        cod = self.cleaned_data["tip_mesaj"]
        if cod == NESELECTAT:
            raise forms.ValidationError("Choose what kind of message this is.", code="neselectat")
        if cod not in self.tipuri:  # checked against the table, not only against the list sent to the browser
            raise forms.ValidationError("Pick a kind of message from the list.", code="tip_necunoscut")
        return self.tipuri[cod]

    def clean_departament(self):
        slug = self.cleaned_data["departament"]
        if slug == NESELECTAT:
            raise forms.ValidationError("Choose the department your message is for.", code="neselectat")
        try:
            return Department.objects.get(slug=slug)
        except Department.DoesNotExist:
            raise forms.ValidationError("Pick a department from the list.", code="departament_necunoscut")

    def clean_mesaj(self):
        text = self.cleaned_data["mesaj"]
        lista = cuvinte(text)
        if not 5 <= len(lista) <= 100:
            raise forms.ValidationError(
                f"Write between 5 and 100 words; this message has {len(lista)}.", code="numar_cuvinte"
            )
        lungi = [c for c in lista if len(c) > 15]
        if lungi:
            raise forms.ValidationError(
                f"Words are 15 characters at most here; “{lungi[0][:20]}” is longer.", code="cuvant_lung"
            )
        return text

    def clean_gdpr(self):
        # The page keeps the send button disabled until this is ticked, but a request can be
        # sent without the page, so the server checks again.
        if self.cleaned_data.get("gdpr") is not True:
            raise forms.ValidationError("We can only answer if you agree that we store your details.", code="fara_acord")
        return True

    def clean_cod_cerere(self):
        cod = self.cleaned_data["cod_cerere"]
        verifica_cod(cod)
        return cod

    # ---- several fields together ----

    def clean(self):
        date_ = super().clean()
        email, confirmare = date_.get("email"), date_.get("confirmare_email")
        if email and confirmare and email != confirmare:
            self.add_error("confirmare_email", "The two email addresses are different.")

        tip, zile = date_.get("tip_mesaj"), date_.get("minim_zile_asteptare")
        if tip and zile is not None and zile < tip.min_days:
            self.add_error(
                "minim_zile_asteptare",
                f"For a {tip.name.lower()}, choose at least {tip.min_days} day{'s' if tip.min_days > 1 else ''}.",
            )

        cnp, nascut = date_.get("cnp"), date_.get("data_nasterii")
        if cnp and nascut and data_din_cnp(cnp) != nascut:
            self.add_error("cnp", "This CNP doesn't match your date of birth.")

        # the signature the label asks for: the message's last word is the family name (both of
        # its words, for a name like Pop-Ionescu)
        nume, mesaj = date_.get("nume"), date_.get("mesaj")
        if nume and mesaj and not semnat(mesaj, nume):
            self.add_error("mesaj", f"Sign your message: end it with your family name, {nume}.")

        # The page only offers the departments of the chosen kind, but the browser could be made to
        # send any pair, so the link table decides.
        departament = date_.get("departament")
        if tip and departament and not tip.departments.filter(pk=departament.pk).exists():
            self.add_error("departament", f"{departament.name} doesn't handle {tip.name.lower()}s. Pick one from the list.")
        return date_


# =====================================================================================
# Task 4: adding an instrument
# =====================================================================================


def la_9(pret):
    """A price rounded to whole lei ending in 9, the way shops write them: 4,583.20 → 4,589."""
    intreg = int(pret.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return Decimal(intreg // 10 * 10 + 9)


class InstrumentForm(forms.ModelForm):
    """A new instrument for the shop. The price isn't typed: it's worked out from two inputs that
    aren't columns, the purchase price and the markup, in the view (see adauga_instrument)."""

    pret_achizitie = forms.DecimalField(
        label="Purchase price (lei)",
        max_digits=9,
        decimal_places=2,
        help_text="What the distributor charges us for one, VAT included.",
        error_messages={
            "required": "Type what we pay for it.",
            "invalid": "Write the price as a number, like 3200.",
            "max_digits": "That's more than we'd ever pay for one instrument.",
            "max_whole_digits": "That's more than we'd ever pay for one instrument.",
            "max_decimal_places": "Bani go to 2 decimals at most.",
        },
    )
    adaos = forms.IntegerField(
        label="Markup (%)",
        help_text="The selling price is the purchase price plus this percentage, rounded to end in 9.",
        error_messages={"required": "Type the markup, like 30.", "invalid": "Write the markup as a whole number."},
    )

    class Meta:
        model = Instrument
        # the columns the form shows; price, date_added, weight, materials, image and services aren't here
        fields = ["name", "description", "category", "brand", "condition", "distributor", "stock", "tags"]
        labels = {
            "name": "Instrument name",
            "description": "Description for the product page",
            "stock": "Units in the shop",
        }
        help_texts = {"tags": "Keywords for the filters, separated by commas: vintage, beginner."}
        error_messages = {
            "name": {"required": "Every instrument needs a name.", "max_length": "Keep the name under 100 characters."},
            "description": {"required": "Write a description for the product page."},
            "category": {"required": "Choose its category.", "invalid_choice": "Choose a category from the list."},
            "brand": {"required": "Choose its brand.", "invalid_choice": "Choose a brand from the list."},
            "distributor": {"invalid_choice": "Choose a distributor from the list."},
            "condition": {"invalid_choice": "Condition is new, used or refurbished."},
            "stock": {"required": "Type how many are in the shop, even if 0.", "invalid": "Write a whole number."},
        }

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        # Two functions defined outside the form, applied in this order: first the links check
        # (also used on the description), then the capitals check.
        self.fields["name"].validators = [fara_linkuri, fara_strigat]
        self.fields["description"].validators = [fara_linkuri]
        # tags: a list typed as text; each tag is checked on its own, and its error starts with its number
        self.fields["tags"].error_messages["item_invalid"] = "Tag %(nth)s:"
        self.fields["tags"].base_field.error_messages["max_length"] = "a tag fits in 30 characters."

    def clean_pret_achizitie(self):
        pret = self.cleaned_data["pret_achizitie"]
        if not Decimal("10") <= pret <= Decimal("100000"):
            raise forms.ValidationError("A purchase price is between 10 and 100,000 lei.", code="pret_achizitie")
        return pret

    def clean_adaos(self):
        adaos = self.cleaned_data["adaos"]
        if not 5 <= adaos <= 150:
            raise forms.ValidationError("The markup is between 5% and 150%.", code="adaos")
        return adaos

    def clean_stock(self):
        stoc = self.cleaned_data["stock"]
        if stoc > 200:
            raise forms.ValidationError("We don't keep more than 200 of one instrument.", code="stoc_mare")
        return stoc

    def clean(self):
        date_ = super().clean()
        # Two fields together: a second-hand instrument is sold with a smaller markup.
        stare, adaos = date_.get("condition"), date_.get("adaos")
        if stare and stare != Instrument.Condition.NEW and adaos is not None and adaos > 60:
            self.add_error("adaos", "Used and refurbished instruments get a markup of 60% at most.")
        return date_

    def pret_vanzare(self):
        """The selling price, from the two extra inputs."""
        date_ = self.cleaned_data
        return la_9(date_["pret_achizitie"] * (1 + Decimal(date_["adaos"]) / 100))



# =====================================================================================
# Lab 6: accounts
# =====================================================================================

# Django's help text for a new password is a list in HTML; the field template wants a sentence.
# It says what settings.AUTH_PASSWORD_VALIDATORS check.
AJUTOR_PAROLA = "At least 8 characters, not only digits, not a common password, and not too close to your username or email."

# The user's own columns, in the order the forms show them
CAMPURI_UTILIZATOR = ["username", "first_name", "last_name", "email", "phone", "country", "county", "city", "street",
                      "primeste_oferte"]
# The address typed at sign-up: it becomes the account's first saved address (views_conturi._prima_adresa).
# "Your details" doesn't show these: the saved addresses are the one place an address is kept and changed.
CAMPURI_ADRESA_CONT = ["country", "county", "city", "street"]
# Lab 7: nobody signs up as "admin" (the admins are told, emailuri.catre_admini)
NUME_REZERVATE = {"admin"}
CAMPURI_PROFIL = ["date_of_birth", "level", "favorite_category"]

ETICHETE_UTILIZATOR = {
    "username": "Username",
    "first_name": "Given name",
    "last_name": "Family name",
    "email": "Email",
    "phone": "Phone",
    "country": "Country",
    "county": "County",
    "city": "Town or city",
    "street": "Street address",
    "primeste_oferte": "Email me offers on the instruments I look at",
}
MESAJE_UTILIZATOR = {
    "username": {
        "required": "Choose a username.",
        "unique": "That username is taken. Try another.",
        "max_length": "A username fits in 150 characters.",
    },
    "first_name": {"required": "Type your given name."},
    "last_name": {"required": "Type your family name."},
    "email": {
        "required": "Type your email: we send order updates there.",
        "invalid": "This doesn't look like an email address.",
        "unique": "There's already an account with this email. Log in instead?",
    },
    "phone": {"required": "Type a phone number, for the courier."},
    "country": {"required": "Type the country."},
    "county": {"required": "Type the county."},
    "city": {"required": "Type the town or city."},
    "street": {"required": "Type the street and number."},
}


class ParteComunaCont(forms.Form):
    """What the sign-up form and the "Your details" form share: the optional details that go to
    the Profile table (they aren't columns of User, so they're declared here by hand), saving
    them, and the check of the county."""

    date_of_birth = forms.DateField(
        label="Date of birth",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        validators=[data_nasterii_plauzibila],
        error_messages={"invalid": "Choose the date from the calendar, or type it as YYYY-MM-DD."},
    )
    level = forms.ChoiceField(
        label="How well do you play?",
        required=False,
        choices=[("", "Rather not say"), *Profile.Level.choices],
        error_messages={"invalid_choice": "Pick a level from the list."},
    )
    favorite_category = forms.ModelChoiceField(
        label="The instruments you like most",
        required=False,
        queryset=Category.objects.all(),
        empty_label="None in particular",
        error_messages={"invalid_choice": "Pick a category from the list."},
    )

    def date_profil(self):
        """The profile's values from the form; {} when the user left every one of them empty."""
        date_ = {camp: self.cleaned_data.get(camp) for camp in CAMPURI_PROFIL}
        return date_ if any(v not in (None, "") for v in date_.values()) else {}

    def salveaza_profil(self, utilizator):
        """Creates, updates or deletes the user's Profile row, so that it exists exactly when at
        least one of its details is filled in."""
        date_ = self.date_profil()
        if date_:
            Profile.objects.update_or_create(user=utilizator, defaults=date_)
        else:
            Profile.objects.filter(user=utilizator).delete()

    def clean_email(self):
        # Django lowercases only the part after @; the whole address, so Ana@ and ana@ are one account
        return self.cleaned_data["email"].lower()

    def clean_username(self):
        """Lab 7: "admin" is refused, in any case. The view tells the site's admins (code "admin").
        Then Django's own check, where there's one (sign-up: no "Ana" next to an "ana")."""
        nume = self.cleaned_data["username"]
        schimbat = getattr(self.instance, "username", None) != nume  # "Your details" of an existing "admin"
        if nume.casefold() in NUME_REZERVATE and schimbat:
            raise forms.ValidationError("You can't use this username. Choose another one.", code="admin")
        verificare = getattr(super(), "clean_username", None)
        return verificare() if verificare else nume

    def clean_county(self):
        """In Romania, the county must be a real one, written properly ("iasi" becomes "Iași").
        The model checks this too (User.clean), for the admin; here the error lands on the field."""
        judet = self.cleaned_data["county"]
        tara = self.data.get(self.add_prefix("country"), "")
        if judet and e_romania(tara):
            return judet_roman(judet)
        return judet

    def clean(self):
        """The address is optional, but whole: a street without a town can't be delivered to. The
        country on its own doesn't make an address (it starts filled in, as Romania)."""
        date_ = super().clean()
        parti = {"street": "Type the street and number too, or leave the address empty.",
                 "city": "Type the town or city too, or leave the address empty.",
                 "county": "Type the county too, or leave the address empty.",
                 "country": "Type the country too, or leave the address empty."}
        if any(date_.get(camp) for camp in ("street", "city", "county")):
            for camp, mesaj in parti.items():
                if not date_.get(camp) and camp not in self.errors:
                    self.add_error(camp, mesaj)
        return date_


def _pregateste(form):
    """What both account forms do to the user's fields: labels, messages, no ":" after labels,
    and the email required (Django's User leaves it optional). Everything else is optional."""
    form.label_suffix = ""
    for nume, camp in form.fields.items():
        if nume in ETICHETE_UTILIZATOR:
            camp.label = ETICHETE_UTILIZATOR[nume]
        camp.error_messages.update(MESAJE_UTILIZATOR.get(nume, {}))
    form.fields["email"].required = True
    form.fields["username"].help_text = "Letters, digits and @ . + - _ only. You log in with it."
    form.fields["phone"].help_text = "For the courier: 0721 000 000, or + and the country code."
    form.fields["phone"].widget.attrs.update({"type": "tel", "autocomplete": "tel"})
    form.fields["email"].widget.attrs["autocomplete"] = "email"
    if "street" in form.fields:  # sign-up only: "Your details" has the saved addresses instead
        form.fields["street"].widget.attrs["autocomplete"] = "street-address"
    form.fields["primeste_oferte"].help_text = "Now and then, when there's a promotion on them. Every email has a link to stop them."


class InregistrareForm(ParteComunaCont, UserCreationForm):
    """Sign up: the user's columns (Django's username, names, email and password, plus ours),
    then the optional profile. UserCreationForm checks that the two passwords match and that the
    password is strong enough (settings.AUTH_PASSWORD_VALIDATORS), and stores it hashed."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = CAMPURI_UTILIZATOR

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _pregateste(self)
        self.fields["password1"].label = "Password"
        self.fields["password1"].help_text = AJUTOR_PAROLA
        self.fields["password2"].label = "Password again"
        self.fields["password2"].help_text = "The same password, to be sure there's no typo."
        self.fields["password1"].error_messages["required"] = "Choose a password."
        self.fields["password2"].error_messages["required"] = "Type the password again."
        self.error_messages["password_mismatch"] = "The two passwords are different."

    # the fields under "Add more now (optional)" on the sign-up page
    CAMPURI_IN_PLUS = ["first_name", "last_name", "phone", "street", "city", "county", *CAMPURI_PROFIL]

    @property
    def detalii_deschise(self):
        """Opens "Add more now" when the form comes back with one of its fields filled in, or
        wrong (the country doesn't count: it's filled in from the start)."""
        if not self.is_bound:
            return False
        if any(c in self.errors for c in [*self.CAMPURI_IN_PLUS, "country"]):
            return True
        return any(self.data.get(self.add_prefix(c), "").strip() for c in self.CAMPURI_IN_PLUS)

    def save(self, commit=True):
        utilizator = super().save(commit=False)
        # Lab 7: the account waits for its email to be confirmed, with the code of the welcome email's link
        utilizator.email_confirmat = False
        utilizator.cod_nou()
        if commit:
            utilizator.save()
            self.save_m2m()
            # no profile details at all: no row in the Profile table
            self.salveaza_profil(utilizator)
        return utilizator


class DateContForm(ParteComunaCont, forms.ModelForm):
    """"Your details": everything but the password and the address, the profile included. The
    addresses are the saved ones, each with its own small form (AdresaForm)."""

    class Meta:
        model = User
        fields = [camp for camp in CAMPURI_UTILIZATOR if camp not in CAMPURI_ADRESA_CONT]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _pregateste(self)
        profil = getattr(self.instance, "profile", None) if self.instance.pk else None
        if profil and not self.is_bound:
            for camp in CAMPURI_PROFIL:
                self.initial[camp] = getattr(profil, camp)

    def save(self, commit=True):
        utilizator = super().save(commit=commit)
        if commit:
            self.salveaza_profil(utilizator)
        return utilizator


class LoginForm(AuthenticationForm):
    """Django's login form, which checks the username and password, plus "keep me logged in"."""

    pastreaza = forms.BooleanField(
        label="Keep me logged in for a day",
        required=False,
        help_text="Unticked, you're logged out when you close the browser.",
    )

    error_messages = {
        "invalid_login": "Wrong username or password. Both are case-sensitive.",
        "inactive": "This account is switched off. Write to us through the contact page.",
        # lab 8: a moderator blocked it
        "blocat": "Your account has been blocked by a moderator, so it can't log in. We emailed you about it; "
                  "to ask why, write to %(email)s.",
        # lab 7: the welcome email's link wasn't opened yet (the page offers to send it again)
        "neconfirmat": "Confirm your email address first: open the link we sent to %(email)s when you signed up.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["username"].label = "Username"
        self.fields["password"].label = "Password"
        self.fields["username"].error_messages["required"] = "Type your username."
        self.fields["password"].error_messages["required"] = "Type your password."

    def confirm_login_allowed(self, user):
        """Runs once the username and password are right: whether this account may log in now."""
        super().confirm_login_allowed(user)  # switched off (is_active)
        if user.blocat:
            raise forms.ValidationError(self.error_messages["blocat"], code="blocat",
                                        params={"email": settings.COMPANY_INFO["email"]})
        if not user.email_confirmat:
            raise forms.ValidationError(self.error_messages["neconfirmat"], code="neconfirmat",
                                        params={"email": email_ascuns(user.email)})


def email_ascuns(adresa):
    """ana.pop@example.com → a•••@example.com: enough for the owner to recognise it, not to copy."""
    nume, _, domeniu = adresa.partition("@")
    return f"{nume[:1]}•••@{domeniu}" if domeniu else adresa


class ParolaForm(PasswordChangeForm):
    """Django's password change form: the old password, then the new one twice."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["old_password"].label = "Current password"
        self.fields["new_password1"].label = "New password"
        self.fields["new_password2"].label = "New password again"
        self.fields["new_password1"].help_text = AJUTOR_PAROLA
        self.fields["old_password"].error_messages["required"] = "Type the password you use now."
        self.fields["new_password1"].error_messages["required"] = "Choose a new password."
        self.fields["new_password2"].error_messages["required"] = "Type the new password again."
        self.error_messages = {
            **self.error_messages,
            "password_incorrect": "That isn't your current password.",
            "password_mismatch": "The two new passwords are different.",
        }


class ParolaNouaForm(SetPasswordForm):
    """Only the new password, twice: for an account made with Google or GitHub, which has no
    password yet, and for the link in a "Forgot your password?" email."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["new_password1"].label = "New password"
        self.fields["new_password2"].label = "New password again"
        self.fields["new_password1"].help_text = AJUTOR_PAROLA
        self.fields["new_password1"].error_messages["required"] = "Choose a password."
        self.fields["new_password2"].error_messages["required"] = "Type the password again."
        self.error_messages = {**self.error_messages, "password_mismatch": "The two passwords are different."}


class ParolaUitataForm(PasswordResetForm):
    """ "Forgot your password?": an email address. Its save() (Django's) emails a link for setting a
    new password to every active account with that address, and stays silent when there's none,
    so the form never tells a stranger whether someone has an account here.

    Django's own form skips accounts without a password. Here those, made with Google or GitHub,
    get the email too: it reminds them how they sign in, and the link adds a password if they
    want one. The email still goes only to the address the account has, so it proves the same
    thing for them as for everyone: whoever opens the link can read that inbox."""

    def __init__(self, *args, utilizator=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["email"].label = "Your account's email address"
        self.fields["email"].error_messages = {
            "required": "Type your email address.",
            "invalid": "That isn't an email address. Check it for typos.",
        }
        if utilizator is not None and utilizator.is_authenticated:
            din_cont(self, {"email": (utilizator.email, "email")})

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        """Django's, sent as an EmailCuLogo, so its HTML has the logo like every other email."""
        context = {**context, "logo": True}
        subiect = "".join(render_to_string(subject_template_name, context).splitlines())
        mesaj = emailuri.EmailCuLogo(subiect, render_to_string(email_template_name, context), from_email, [to_email])
        if html_email_template_name:
            mesaj.attach_alternative(render_to_string(html_email_template_name, context), "text/html")
        try:
            mesaj.send()
        except Exception:
            # like Django's own: the page still says "sent", so it doesn't tell who has an account
            emailuri.jurnal.exception("Couldn't send the password reset email to account %s", context["user"].pk)

    def get_users(self, email):
        camp = User.get_email_field_name()
        conturi = User._default_manager.filter(**{f"{camp}__iexact": email, "is_active": True})
        # __iexact is the database's idea of "the same letters"; this is Unicode's, stricter, the
        # one Django uses too: it keeps lookalike addresses from receiving someone else's link
        cauta = unicodedata.normalize("NFKC", email).casefold()
        return (c for c in conturi if unicodedata.normalize("NFKC", getattr(c, camp)).casefold() == cauta)


# ---------- Placing an order (the cart's last step) ----------


class ComandaForm(forms.Form):
    """Checkout: who it's for, how it's delivered, how it's paid. The instruments come from the cart.

    A guest types everything, the email address too. An account picks one of its saved addresses,
    or the address in its details, or types a new one and can keep it; and with saved cards it can
    pay with one of them on this page, without going to Stripe's. What the account already has
    (its name and phone) is filled in and locked (din_cont).
    """

    CURIER, RIDICARE = "curier", "ridicare"
    NOUA = "noua"  # "a new address" among the saved ones
    CONT = "cont"  # the address in the account's own details ("Your details", or typed at sign-up)

    email = forms.EmailField(
        label="Email",
        required=False,
        help_text="For the confirmation, and the updates on its way to you.",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    livrare = forms.ChoiceField(
        label="Delivery",
        choices=[(CURIER, "By courier, to an address"), (RIDICARE, "Collect it from the shop")],
        widget=forms.RadioSelect,
        initial=CURIER,
    )
    adresa = forms.ChoiceField(label="Address", required=False, widget=forms.RadioSelect)
    nume = forms.CharField(label="Full name", max_length=150, required=False,
                           widget=forms.TextInput(attrs={"autocomplete": "name"}))
    telefon = forms.CharField(label="Phone", max_length=20, required=False, validators=[telefon_valid],
                              help_text="The courier calls before coming.", widget=forms.TextInput(attrs={"autocomplete": "tel"}))
    strada = forms.CharField(label="Street and number", max_length=120, required=False, validators=[strada_cu_numar],
                             help_text="Then the building and apartment, if there are any.",
                             widget=forms.TextInput(attrs={"autocomplete": "street-address"}))
    oras = forms.CharField(label="City or village", max_length=60, required=False, validators=[majuscula_si_litere],
                           widget=forms.TextInput(attrs={"autocomplete": "address-level2"}))
    judet = forms.CharField(label="County", max_length=60, required=False, help_text="Or București.",
                            widget=forms.TextInput(attrs={"autocomplete": "address-level1"}))
    salveaza = forms.BooleanField(label="Save this address to my account", required=False, initial=True)
    # the values: a saved card ("card:pm_..."), a new card ("card"), or cash; set in __init__
    plata = forms.ChoiceField(label="Payment", widget=forms.RadioSelect)

    def __init__(self, *args, utilizator, adrese=(), carduri=(), plata_card=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.utilizator = utilizator if utilizator.is_authenticated else None
        self.adrese = {str(a.pk): a for a in adrese}
        self.carduri = {f"card:{c['id']}": c for c in carduri}
        self.adresa_aleasa = None
        self.adresa_contului = False
        self.id_card = ""

        if self.utilizator is None:
            self.fields["email"].required = True
            del self.fields["adresa"], self.fields["salveaza"]
        else:
            del self.fields["email"]
            alegeri = []
            if self.cont_are_adresa():
                u = self.utilizator
                alegeri.append((self.CONT, format_html(
                    '<strong>{}</strong><span class="alegere-detaliu">{}</span>', "Your address",
                    f"{u.get_full_name()}, {u.street}, {u.city}, {u.county}")))
            alegeri += [
                (cheie, format_html('<strong>{}</strong><span class="alegere-detaliu">{}</span>', a.label,
                                    f"{a.full_name}, {a.street}, {a.city}, {a.county}"))
                for cheie, a in self.adrese.items()
            ]
            self.fields["adresa"].choices = alegeri + [(self.NOUA, format_html("<strong>{}</strong>", "A new address"))]
            implicita = next((cheie for cheie, a in self.adrese.items() if a.is_default), None)
            self.fields["adresa"].initial = implicita or (alegeri[0][0] if alegeri else self.NOUA)
            # who receives or collects it: the account's own name and phone, locked
            blocate = din_cont(self, {"nume": (utilizator.get_full_name(), "first_name"),
                                      "telefon": (utilizator.phone, "phone")})
            for nume in blocate:
                self.initial.pop(nume, None)  # a choice kept from before can't stand in for the account's value

        alegeri = []
        if plata_card:
            alegeri += [
                (f"card:{c['id']}", format_html('<strong>{}</strong><span class="alegere-detaliu">Expires {}. Paid here, at once.</span>',
                                                c["eticheta"], c["expira"]))
                for c in carduri
            ]
            detaliu = "On Stripe's secure page, after this one. Your card details never reach our site."
            alegeri.append((Order.Payment.CARD, format_html('<strong>{}</strong><span class="alegere-detaliu">{}</span>',
                                                            "A new card" if carduri else "By card", detaliu)))
        alegeri.append((Order.Payment.CASH_ON_DELIVERY, format_html(
            '<strong>{}</strong><span class="alegere-detaliu">{}</span>', "In cash, to the courier", "Only with the courier.")))
        self.fields["plata"].choices = alegeri
        self.fields["plata"].initial = alegeri[0][0]

    @property
    def curier(self):
        return self.cleaned_data.get("livrare") == self.CURIER

    @property
    def cu_cardul(self):
        return self.cleaned_data.get("plata", "").startswith(Order.Payment.CARD)

    @property
    def adresa_noua(self):
        """Typed here, not one of the saved ones."""
        return self.curier and self.adresa_aleasa is None and not self.adresa_contului

    def cont_are_adresa(self):
        """The account's details hold a whole address in Romania, with a name and phone for the
        courier, that isn't also among its saved addresses: then it's offered as "Your address"."""
        u = self.utilizator
        if not (u and u.street and u.city and u.county and u.phone and u.get_full_name() and e_romania(u.country)):
            return False
        try:
            judet_roman(u.county)  # a county the courier knows
        except forms.ValidationError:
            return False
        return not any(a.street.casefold() == u.street.casefold() and a.city.casefold() == u.city.casefold()
                       for a in self.adrese.values())

    def clean_judet(self):
        judet = self.cleaned_data["judet"].strip()
        return judet_roman(judet) if judet else ""

    def clean(self):
        valori = super().clean()
        lipsa = []
        if self.curier:
            if self.utilizator and valori.get("adresa") in self.adrese:
                self.adresa_aleasa = self.adrese[valori["adresa"]]
            elif self.utilizator and valori.get("adresa") == self.CONT and self.cont_are_adresa():
                self.adresa_contului = True
            elif self.utilizator and valori.get("adresa") not in (self.NOUA, "", None):
                self.add_error("adresa", "Choose one of your addresses, or a new one.")
            else:
                lipsa = ["nume", "telefon", "strada", "oras", "judet"]
        else:
            lipsa = ["nume", "telefon"]  # for collecting it: whose it is, and a phone if we need to call
        for camp in lipsa:
            if not valori.get(camp) and camp not in self.errors:
                self.add_error(camp, "Fill this in.")

        plata = valori.get("plata", "")
        if plata.startswith("card:"):
            self.id_card = plata.removeprefix("card:")
        if plata == Order.Payment.CASH_ON_DELIVERY and valori.get("livrare") == self.RIDICARE:
            # the same rule as the order_cash_needs_courier constraint in models.py
            self.add_error("plata", "Cash is paid to the courier. To collect it from the shop, pay by card now.")
        return valori

    def date_comanda(self):
        """What plaseaza_comanda() needs to know about the customer and the address."""
        v = self.cleaned_data
        date_ = {
            "email": self.utilizator.email if self.utilizator else v["email"].lower(),
            "nume": v.get("nume") or (self.utilizator.get_full_name() if self.utilizator else ""),
            "telefon": v.get("telefon") or (self.utilizator.phone if self.utilizator else ""),
            "curier": self.curier,
            "plata": Order.Payment.CARD if self.cu_cardul else v["plata"],
            "utilizator": self.utilizator,
        }
        if self.adresa_aleasa:
            a = self.adresa_aleasa
            date_.update(nume=a.full_name, telefon=a.phone, strada=a.street, oras=a.city, judet=a.county)
        elif self.adresa_contului:
            u = self.utilizator
            date_.update(nume=u.get_full_name(), telefon=u.phone, strada=u.street, oras=u.city, judet=judet_roman(u.county))
        elif self.curier:
            date_.update(strada=v["strada"], oras=v["oras"], judet=v["judet"])
        return date_

    def rezumat(self):
        """Everything about the order except its lines, for the window that asks to confirm it:
        [(what, the answer)], and whether the next step is paying by card."""
        d = self.date_comanda()
        if d["curier"]:
            livrare = ("Delivery", "By courier, free")
            unde = ("Deliver to", f"{d['nume']}, {d['strada']}, {d['oras']}, {d['judet']}, Romania")
        else:
            livrare = ("Delivery", "Collected from the shop")
            unde = ("Collected by", d["nume"])
        plata = self.cleaned_data["plata"]
        if plata in self.carduri:
            cum = f"{self.carduri[plata]['eticheta']}, charged when you confirm"
        elif self.cu_cardul:
            cum = "By card, on Stripe's secure page, next"
        else:
            cum = "In cash, to the courier"
        return {
            "randuri": [livrare, unde, ("Phone", d["telefon"]), ("Emails go to", d["email"]), ("Payment", cum)],
            "cu_cardul": self.cu_cardul,
        }


class AdresaForm(forms.ModelForm):
    """A saved address, in the addresses' window on "Your details" (adresa.html)."""

    class Meta:
        model = Address
        fields = ["label", "full_name", "phone", "street", "city", "county", "is_default"]
        labels = {"full_name": "Recipient's full name", "street": "Street and number", "city": "City or village",
                  "is_default": "Use it first at checkout"}
        widgets = {
            "full_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel"}),
            "street": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "county": forms.TextInput(attrs={"autocomplete": "address-level1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""


class ReturForm(forms.Form):
    """Sending a delivered order back: why, and (paid in cash) where the money goes."""

    MOTIVE = [
        ("changed_mind", "I changed my mind"),
        ("not_as_expected", "It isn't what I expected"),
        ("damaged", "It arrived damaged"),
        ("wrong_item", "It isn't what I ordered"),
        ("other", "Another reason"),
    ]
    motiv = forms.ChoiceField(label="Why are you sending it back?", choices=MOTIVE, widget=forms.RadioSelect,
                              error_messages={"required": "Choose a reason."})
    detalii = forms.CharField(label="Anything to add?", required=False, max_length=150,
                              widget=forms.Textarea(attrs={"rows": 3}), help_text="Optional. It helps our workshop.")
    iban = forms.CharField(label="Your IBAN, for the refund", required=False, max_length=42,
                           help_text="You paid in cash, so the money comes back by bank transfer.")

    def __init__(self, *args, cu_iban, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        if cu_iban:
            self.fields["iban"].required = True
            self.fields["iban"].error_messages["required"] = "Add the IBAN of the account the refund goes to."
        else:
            del self.fields["iban"]

    def clean_iban(self):
        iban = iban_curat(self.cleaned_data["iban"])
        iban_valid(iban)
        return iban

    def text_motiv(self):
        motiv = dict(self.MOTIVE)[self.cleaned_data["motiv"]]
        detalii = self.cleaned_data.get("detalii", "").strip()
        return f"{motiv}: {detalii}"[:200] if detalii else motiv


class UrmarireForm(forms.Form):
    """"Track an order", for a guest: the order's number and the email it was placed with."""

    numar = forms.IntegerField(label="Order number", min_value=1, help_text="It's in the confirmation email's subject.")
    email = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    def __init__(self, *args, utilizator=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        if utilizator is not None and utilizator.is_authenticated:
            din_cont(self, {"email": (utilizator.email, "email")})


# =====================================================================================
# Lab 7, task 2: a promotion, emailed by category (promotii.py)
# =====================================================================================


class PromotieForm(forms.ModelForm):
    """/promotii: the promotion's name, how long it lasts, the email's subject and message, its
    categories (only those with an email template; all ticked at first), and who gets it."""

    zile = forms.IntegerField(
        label="How long it lasts, in days",
        min_value=1,
        max_value=90,
        initial=7,
        help_text="It ends this many days from now, at this time of day.",
        error_messages={
            "required": "Say how many days it lasts.",
            "min_value": "A promotion lasts at least a day.",
            "max_value": "At most 90 days: a longer one isn't a promotion any more.",
            "invalid": "Write the days as a number, like 7.",
        },
    )

    class Meta:
        model = Promotie
        fields = ["nume", "subiect", "mesaj", "categorii", "vizualizari_minime"]
        labels = {
            "nume": "Name of the promotion",
            "subiect": "Email subject",
            "mesaj": "Message",
            "categorii": "For these categories",
            "vizualizari_minime": "Views needed",
        }
        help_texts = {
            "nume": "Shown in the emails, like: Winter setup week.",
            "mesaj": "Goes into every email, after the greeting. Each category's template adds its own words around it.",
            "categorii": "Only the categories with an email template are here. Each gets its own email.",
        }
        widgets = {
            "categorii": forms.CheckboxSelectMultiple,
            "mesaj": forms.Textarea(attrs={"rows": 5}),
        }
        error_messages = {
            "nume": {"required": "Give the promotion a name.", "max_length": "Keep the name under 100 characters."},
            "subiect": {"required": "Write the email's subject.", "max_length": "Keep the subject under 150 characters."},
            "mesaj": {"required": "Write the message.", "max_length": "Keep the message under 2000 characters."},
            "categorii": {"required": "Tick at least one category.", "invalid_choice": "That category has no email template."},
            "vizualizari_minime": {"required": "Say how many views are needed.", "invalid": "Write a number, like 2."},
        }

    def __init__(self, *args, **kwargs):
        from .promotii import categorii_cu_sablon  # promotii imports this module's neighbours

        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        camp = self.fields["categorii"]
        camp.queryset = categorii_cu_sablon()
        if not self.is_bound:
            camp.initial = list(camp.queryset)  # the lab: all of them ticked at first
        n = settings.VIZUALIZARI_PASTRATE
        vizualizari = self.fields["vizualizari_minime"]
        vizualizari.initial = settings.PROMOTII_VIZUALIZARI_MINIME
        vizualizari.min_value, vizualizari.max_value = 1, n - 1
        vizualizari.widget.attrs.update({"min": 1, "max": n - 1})
        vizualizari.help_text = (
            f"Who gets it: the accounts that looked at at least this many instruments of the category, "
            f"among the last {n} each one looked at. From 1 to {n - 1}."
        )

    def clean_vizualizari_minime(self):
        numar = self.cleaned_data["vizualizari_minime"]
        n = settings.VIZUALIZARI_PASTRATE
        if not 1 <= numar < n:
            raise forms.ValidationError(f"Between 1 and {n - 1}: each account keeps only its last {n} views.", code="interval")
        return numar
