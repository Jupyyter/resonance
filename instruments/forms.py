"""The site's forms (lab 5): the instrument filters, the contact form, and adding an instrument.

A form class lists its fields; each field turns what the browser sent (always text) into a Python
value and checks it. form.is_valid() runs, in order: each field's own checks and validators=[...],
then the form's clean_<field>() methods, then clean() for checks that need several fields.
Every error lands in form.errors, which the templates show next to the field.

The texts are in _(...), gettext_lazy: translated when they're shown, in the page's language
(docs/limbi.md). The fields are made once, when the server starts, before there's any page.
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
from django.utils import translation
from django.utils.translation import get_language, ngettext
from django.utils.translation import gettext_lazy as _

from . import emailuri, monede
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
    numar_comanda_curat,
    strada_cu_numar,
    telefon_valid,
)
from .vocabular import cuvant, enumerare, plural_tip

# What a calendar's box (<input type="date">) sends and shows is always year-month-day, in every
# language. Without it, Django writes the page's own format (17.05.1999 in Romanian), which the
# browser can't read, and the box looks empty.
CALENDAR = "%Y-%m-%d"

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

SORTARI = [("name", _("Name")), ("price", _("Price")), ("date", _("Date added")), ("stock", _("Stock"))]
PER_PAGINA = [6, 12, 18, 24]  # each divides by 1, 2 and 3, so every row of the grid is full
COLOANE = [1, 2, 3]


class FiltruInstrumenteForm(forms.Form):
    """A filter for every column of the instruments table. Every field is optional: left empty,
    it doesn't filter, so the empty form shows every instrument.

    The field names are the names in the address (?nume=strat&pret_max=5000), so a filtered list
    can be bookmarked or shared, and the older parameters (tag, by, sort, page) keep working.

    The two prices are in the page's currency. The address says which one, next to them
    (&moneda=ron), so the view can turn them into the other for a page in the other language.
    """

    nume = forms.CharField(
        label=_("Name"),
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Stratocaster"}),
        error_messages={"max_length": _("Keep the name under 60 characters.")},
    )
    descriere = forms.CharField(
        label=_("Description mentions"),
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": _("maple")}),
        error_messages={"max_length": _("Keep it under 60 characters.")},
    )
    pret_min = forms.DecimalField(
        label=_("Price from"),
        required=False,
        min_value=0,
        max_digits=9,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "1", "placeholder": _("from (0)")}),
        error_messages={
            "min_value": _("Prices start at 0."),
            "invalid": _("Write the price as a number, like 1500."),
            "max_digits": _("That's more than any instrument costs."),
            "max_whole_digits": _("That's more than any instrument costs."),
            "max_decimal_places": _("Prices go to 2 decimals at most."),
        },
    )
    pret_max = forms.DecimalField(
        label=_("Price to"),
        required=False,
        min_value=0,
        max_digits=9,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "1", "placeholder": _("to (any)")}),
        error_messages={
            "min_value": _("Prices start at 0."),
            "invalid": _("Write the price as a number, like 5000."),
            "max_digits": _("That's more than any instrument costs."),
            "max_whole_digits": _("That's more than any instrument costs."),
            "max_decimal_places": _("Prices go to 2 decimals at most."),
        },
    )
    # to_field_name="name": the address says ?categorie=Basses, not ?categorie=3
    categorie = forms.ModelChoiceField(
        label=_("Category"),
        queryset=Category.objects.order_by("display_order", "name"),
        to_field_name="name",
        required=False,
        empty_label=_("All categories"),
        error_messages={"invalid_choice": _("There's no such category.")},
    )
    brand = forms.ModelChoiceField(
        label=_("Brand"),
        queryset=Brand.objects.all(),
        to_field_name="name",
        required=False,
        empty_label=_("Any brand"),
        error_messages={"invalid_choice": _("There's no such brand in the shop.")},
    )
    distribuitor = forms.ModelChoiceField(
        label=_("Supplied by"),
        queryset=Distributor.objects.all(),
        to_field_name="name",
        required=False,
        empty_label=_("Any supplier"),
        error_messages={"invalid_choice": _("There's no such supplier.")},
    )
    serviciu = forms.ModelChoiceField(
        label=_("Offers the service"),
        queryset=Service.objects.all(),
        to_field_name="name",
        required=False,
        empty_label=_("Any service"),
        error_messages={"invalid_choice": _("There's no such service.")},
    )
    stare = forms.ChoiceField(
        label=_("Condition"),
        required=False,
        choices=[("", _("Any condition")), *Instrument.Condition.choices],
        error_messages={"invalid_choice": _("Condition is new, used or refurbished.")},
    )
    stoc = forms.ChoiceField(
        label=_("Stock"),
        required=False,
        choices=[("", _("Any")), ("disponibil", _("In stock")), ("limitat", _("Only a few left")), ("epuizat", _("Sold out"))],
        error_messages={"invalid_choice": _("Pick one of the stock options.")},
    )
    stangaci = forms.ChoiceField(
        label=_("Left-handed"),
        required=False,
        choices=[("", _("Either")), ("da", _("Left-handed only")), ("nu", _("Right-handed only"))],
        error_messages={"invalid_choice": _("Pick left-handed, right-handed or either.")},
    )
    greutate_max = forms.FloatField(
        label=_("Weighs at most (kg)"),
        required=False,
        min_value=0.5,
        max_value=200,
        widget=forms.NumberInput(attrs={"step": "0.5", "placeholder": _("any")}),
        error_messages={
            "min_value": _("No instrument weighs under half a kilogram."),
            "max_value": _("Our heaviest instruments weigh well under 200 kg."),
            "invalid": _("Write the weight as a number, like 4.5."),
        },
    )
    material = forms.ChoiceField(
        label=_("Made of"),
        required=False,
        error_messages={"invalid_choice": _("None of these instruments is made of %(value)s.")},
    )
    adaugat_de_la = forms.DateField(
        label=_("Added from"),
        required=False,
        widget=forms.DateInput(format=CALENDAR, attrs={"type": "date"}),
        error_messages={"invalid": _("Pick a date from the calendar.")},
    )
    adaugat_pana_la = forms.DateField(
        label=_("Added until"),
        required=False,
        widget=forms.DateInput(format=CALENDAR, attrs={"type": "date"}),
        error_messages={"invalid": _("Pick a date from the calendar.")},
    )
    cu_imagine = forms.BooleanField(label=_("Only with a photo"), required=False)
    # the 3D model's three columns: whether there is one, its finish, and who made it
    cu_model_3d = forms.BooleanField(label=_("Only with a 3D model"), required=False)
    finisaj_3d = forms.ChoiceField(
        label=_("3D model finish"),
        required=False,
        error_messages={"invalid_choice": _("No 3D model on this page comes in %(value)s.")},
    )
    credit_3d = forms.CharField(
        label=_("3D model credit"),
        required=False,
        max_length=60,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "CC BY"}),
        error_messages={"max_length": _("Keep it under 60 characters.")},
    )
    tag = forms.MultipleChoiceField(
        label=_("Tags"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        error_messages={"invalid_choice": _("No instrument on this page is tagged %(value)s.")},
    )
    by = forms.ChoiceField(
        label=_("Sort by"),
        required=False,
        choices=[("", _("Newest first")), *SORTARI],
        error_messages={"invalid_choice": _("Instruments sort by name, price, date added or stock, not by %(value)s.")},
    )
    sort = forms.ChoiceField(
        label=_("Order"),
        required=False,
        choices=[("a", _("Ascending")), ("d", _("Descending"))],
        error_messages={"invalid_choice": _("The order is a (ascending) or d (descending), not %(value)s.")},
    )
    per_pagina = forms.TypedChoiceField(
        label=_("Per page"),
        required=False,
        coerce=int,
        empty_value=None,
        choices=[(n, str(n)) for n in PER_PAGINA],
        error_messages={"invalid_choice": _("A page shows 6, 12, 18 or 24 instruments.")},
    )
    coloane = forms.TypedChoiceField(
        label=_("Columns"),
        required=False,
        coerce=int,
        empty_value=None,
        choices=[(n, str(n)) for n in COLOANE],
        error_messages={"invalid_choice": _("The grid has 1, 2 or 3 columns.")},
    )

    def __init__(self, *args, categorie=None, taguri=(), materiale=(), finisaje=(), **kwargs):
        kwargs.setdefault("label_suffix", "")  # labels without a ":" at the end
        super().__init__(*args, **kwargs)
        self.categorie = categorie
        # choices that depend on the page: its own tags, materials and 3D model finishes
        # (sent in English, the way the database has them; shown in the page's language)
        self.fields["tag"].choices = [(t, cuvant(t, "tag")) for t in taguri]
        self.fields["material"].choices = [("", _("Any material")), *((m, cuvant(m, "material")) for m in materiale)]
        self.fields["finisaj_3d"].choices = [("", _("Any finish")), *((f, f) for f in finisaje)]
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
            raise forms.ValidationError(_("Type at least 2 letters of the name."), code="prea_scurt")
        return nume

    def clean_descriere(self):
        text = self.cleaned_data["descriere"].strip()
        if text and not cuvinte(text):
            raise forms.ValidationError(_("Type a word to look for, not only punctuation."), code="fara_cuvinte")
        return text

    def clean_credit_3d(self):
        text = self.cleaned_data["credit_3d"].strip()
        if text and not cuvinte(text):
            raise forms.ValidationError(_("Type a name or a licence, not only punctuation."), code="fara_cuvinte")
        return text

    def clean_adaugat_de_la(self):
        zi = self.cleaned_data["adaugat_de_la"]
        if zi and zi > date.today():
            raise forms.ValidationError(_("No instrument was added in the future: pick today or earlier."), code="viitor")
        return zi

    def clean(self):
        date_ = super().clean()
        pret_min, pret_max = date_.get("pret_min"), date_.get("pret_max")
        if pret_min is not None and pret_max is not None and pret_min > pret_max:
            self.add_error("pret_max", _("The highest price can't be lower than the lowest one."))
        de_la, pana_la = date_.get("adaugat_de_la"), date_.get("adaugat_pana_la")
        if de_la and pana_la and de_la > pana_la:
            self.add_error("adaugat_pana_la", _("This date comes before the first one: swap them."))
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
        raise forms.ValidationError(_("This form was opened too long ago. Reload the page and send it again."), code="expirat")
    except signing.BadSignature:
        raise forms.ValidationError(_("This request code wasn't made by our site."), code="cod_invalid")
    if not re.fullmatch(r"[0-9a-f]{8}", aleator):
        raise forms.ValidationError(_("This request code wasn't made by our site."), code="cod_invalid")
    return aleator


def semnat(text, nume):
    """True if the text's last words are the name's words, in any case: "... Thank you, Pop." is
    signed by Pop. Words as the lab counts them: runs of letters and digits."""
    cuvinte_nume = [c.casefold() for c in cuvinte(nume)]
    ultimele = [c.casefold() for c in cuvinte(text)[-len(cuvinte_nume):]] if cuvinte_nume else []
    return bool(cuvinte_nume) and ultimele == cuvinte_nume


def eticheta_zile():
    """The label of the days field, from the message types table: what it says is what's checked.
    "Days you can wait for an answer: at least 4 for requests and reviews; ... At most 30." """
    pe_minim = {}
    for tip in MessageType.objects.order_by("-min_days", "name"):
        pe_minim.setdefault(tip.min_days, []).append(plural_tip(tip))
    parti = [_("at least %(zile)s for %(tipuri)s") % {"zile": zile, "tipuri": enumerare(tipuri)} for zile, tipuri in pe_minim.items()]
    return _("Days you can wait for an answer: %(minime)s. At most 30.") % {"minime": "; ".join(parti)}


class ContactForm(forms.Form):
    """The contact form. Nothing is saved to the database: a valid message becomes a JSON file
    in Mesaje_nerezolvate/<department>/ (see contact.py)."""

    required_css_class = "camp-obligatoriu"

    nume = forms.CharField(
        label=_("Family name"),
        max_length=10,
        validators=[majuscula_si_litere, majuscula_dupa_separator],
        error_messages={"required": _("Tell us your family name."), "max_length": _("The family name fits in 10 characters here.")},
    )
    prenume = forms.CharField(
        label=_("Given names"),
        required=False,
        max_length=30,
        validators=[majuscula_si_litere, majuscula_dupa_separator],  # validators don't run on an empty field
        help_text=_("Separate several given names with a space or a hyphen: Ana Maria or Ana-Maria."),
        error_messages={"max_length": _("Given names fit in 30 characters here.")},
    )
    cnp = forms.CharField(
        label=_("CNP"),
        required=False,
        max_length=13,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
        help_text=_("Optional. Your personal numeric code, 13 digits."),
        error_messages={"max_length": _("A CNP has exactly 13 digits.")},
    )
    data_nasterii = forms.DateField(
        label=_("Date of birth"),
        widget=forms.DateInput(format=CALENDAR, attrs={"type": "date"}),  # the browser's calendar
        validators=[major],
        error_messages={"required": _("Tell us your date of birth."), "invalid": _("Pick the date from the calendar.")},
    )
    email = forms.EmailField(
        label=_("Email"),
        validators=[fara_email_temporar],
        error_messages={"required": _("We need an email address to answer you."), "invalid": _("This isn't a valid email address.")},
    )
    confirmare_email = forms.EmailField(
        label=_("Email again"),
        error_messages={"required": _("Type your email address a second time."), "invalid": _("This isn't a valid email address.")},
    )
    telefon = forms.CharField(
        label=_("Phone"),
        required=False,
        max_length=20,
        help_text=_("Optional. Romanian numbers as 0721 000 000; others with the country code: +44 20 0000 0000."),
        validators=[telefon_valid],
        error_messages={"max_length": _("A phone number fits in 20 characters.")},
    )
    tip_mesaj = forms.ChoiceField(
        label=_("Kind of message"),
        initial=NESELECTAT,
        error_messages={"invalid_choice": _("Pick a kind of message from the list.")},
    )
    departament = forms.ChoiceField(
        label=_("Send it to"),
        initial=NESELECTAT,
        error_messages={"invalid_choice": _("Pick a department from the list.")},
    )
    subiect = forms.CharField(
        label=_("Subject"),
        max_length=100,
        validators=[majuscula_si_litere, fara_linkuri],
        error_messages={"required": _("Give your message a subject."), "max_length": _("Keep the subject under 100 characters.")},
    )
    minim_zile_asteptare = forms.IntegerField(
        min_value=1,
        max_value=30,
        error_messages={
            "required": _("Tell us how many days you can wait for an answer."),
            "invalid": _("Write a whole number of days."),
            "min_value": _("Wait at least 1 day."),
            "max_value": _("We answer within 30 days, so choose 30 at most."),
        },
    )
    mesaj = forms.CharField(
        # the label asks for the signature, which clean() checks
        label=_("Your message, signed with your family name at the end"),
        widget=forms.Textarea(attrs={"rows": 7}),
        validators=[fara_linkuri],
        error_messages={"required": _("Write your message.")},
    )
    imagine1 = forms.ImageField(label=_("Image"), required=False, error_messages={"invalid_image": _("This file isn't an image we can open.")})
    imagine2 = forms.ImageField(label=_("Second image"), required=False, error_messages={"invalid_image": _("This file isn't an image we can open.")})
    imagine3 = forms.ImageField(label=_("Third image"), required=False, error_messages={"invalid_image": _("This file isn't an image we can open.")})
    gdpr = forms.BooleanField(
        label=_("I agree that Resonance stores these details to answer my message."),
        error_messages={"required": _("We can only answer if you agree that we store your details.")},
    )
    cod_cerere = forms.CharField(widget=forms.HiddenInput, error_messages={"required": _("This form is missing its request code. Reload the page.")})

    def __init__(self, *args, utilizator=None, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        # The choices come from the database, so a new message type or department appears by itself.
        self.tipuri = {t.code: t for t in MessageType.objects.prefetch_related("departments")}
        self.fields["tip_mesaj"].choices = [(NESELECTAT, _("Not selected")), *((c, t.nume_local) for c, t in self.tipuri.items())]
        self.fields["departament"].choices = [(NESELECTAT, _("Not selected")), *((d.slug, d.nume_local) for d in Department.objects.all())]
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
        return {c: [[d.slug, d.nume_local] for d in t.departments.all()] for c, t in self.tipuri.items()}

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
            raise forms.ValidationError(_("Choose what kind of message this is."), code="neselectat")
        if cod not in self.tipuri:  # checked against the table, not only against the list sent to the browser
            raise forms.ValidationError(_("Pick a kind of message from the list."), code="tip_necunoscut")
        return self.tipuri[cod]

    def clean_departament(self):
        slug = self.cleaned_data["departament"]
        if slug == NESELECTAT:
            raise forms.ValidationError(_("Choose the department your message is for."), code="neselectat")
        try:
            return Department.objects.get(slug=slug)
        except Department.DoesNotExist:
            raise forms.ValidationError(_("Pick a department from the list."), code="departament_necunoscut")

    def clean_mesaj(self):
        text = self.cleaned_data["mesaj"]
        lista = cuvinte(text)
        if not 5 <= len(lista) <= 100:
            raise forms.ValidationError(
                _("Write between 5 and 100 words; this message has %(n)s."), code="numar_cuvinte", params={"n": len(lista)}
            )
        lungi = [c for c in lista if len(c) > 15]
        if lungi:
            raise forms.ValidationError(
                _("Words are 15 characters at most here; “%(cuvant)s” is longer."), code="cuvant_lung",
                params={"cuvant": lungi[0][:20]},
            )
        return text

    def clean_gdpr(self):
        # The page keeps the send button disabled until this is ticked, but a request can be
        # sent without the page, so the server checks again.
        if self.cleaned_data.get("gdpr") is not True:
            raise forms.ValidationError(_("We can only answer if you agree that we store your details."), code="fara_acord")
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
            self.add_error("confirmare_email", _("The two email addresses are different."))

        tip, zile = date_.get("tip_mesaj"), date_.get("minim_zile_asteptare")
        if tip and zile is not None and zile < tip.min_days:
            self.add_error(
                "minim_zile_asteptare",
                ngettext("For this kind of message (%(tip)s), choose at least %(zile)s day.",
                         "For this kind of message (%(tip)s), choose at least %(zile)s days.", tip.min_days)
                % {"tip": tip.nume_local.lower(), "zile": tip.min_days},
            )

        cnp, nascut = date_.get("cnp"), date_.get("data_nasterii")
        if cnp and nascut and data_din_cnp(cnp) != nascut:
            self.add_error("cnp", _("This CNP doesn't match your date of birth."))

        # the signature the label asks for: the message's last word is the family name (both of
        # its words, for a name like Pop-Ionescu)
        nume, mesaj = date_.get("nume"), date_.get("mesaj")
        if nume and mesaj and not semnat(mesaj, nume):
            self.add_error("mesaj", _("Sign your message: end it with your family name, %(nume)s.") % {"nume": nume})

        # The page only offers the departments of the chosen kind, but the browser could be made to
        # send any pair, so the link table decides.
        departament = date_.get("departament")
        if tip and departament and not tip.departments.filter(pk=departament.pk).exists():
            self.add_error("departament", _("%(departament)s doesn't handle %(tipuri)s. Pick one from the list.") % {
                "departament": departament.nume_local, "tipuri": plural_tip(tip),
            })
        return date_


# =====================================================================================
# Task 4: adding an instrument
# =====================================================================================


def la_9(pret):
    """A price rounded to whole lei ending in 9, the way shops write them: 4,583.20 → 4,589."""
    intreg = int(pret.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return Decimal(intreg // 10 * 10 + 9)


# the lowest and the highest purchase price, in each currency it can be typed in
PRET_ACHIZITIE = {monede.LEI: (10, 100_000), monede.EURO: (2, 20_000)}


class InstrumentForm(forms.ModelForm):
    """A new instrument for the shop. The price isn't typed: it's worked out from two inputs that
    aren't columns, the purchase price and the markup, in the view (see adauga_instrument).

    The purchase price is typed in the page's currency (monede.py), and the instrument's is saved in
    lei, like every price in the database."""

    pret_achizitie = forms.DecimalField(
        label=_("Purchase price"),  # __init__ adds the currency
        max_digits=9,
        decimal_places=2,
        help_text=_("What the distributor charges us for one, VAT included."),
        error_messages={
            "required": _("Type what we pay for it."),
            "invalid": _("Write the price as a number, like 3200."),
            "max_digits": _("That's more than we'd ever pay for one instrument."),
            "max_whole_digits": _("That's more than we'd ever pay for one instrument."),
            "max_decimal_places": _("Prices go to 2 decimals at most."),
        },
    )
    adaos = forms.IntegerField(
        label=_("Markup (%)"),
        help_text=_("The selling price is the purchase price plus this percentage, rounded so that in lei it ends in 9."),
        error_messages={"required": _("Type the markup, like 30."), "invalid": _("Write the markup as a whole number.")},
    )

    class Meta:
        model = Instrument
        # the columns the form shows; price, date_added, weight, materials, image and services aren't here
        fields = ["name", "description", "description_ro", "category", "brand", "condition", "distributor", "stock", "tags"]
        labels = {
            "name": _("Instrument name"),
            "description": _("Description for the product page"),
            "description_ro": _("The same, in Romanian"),
            "stock": _("Units in the shop"),
        }
        help_texts = {
            "tags": _("Keywords for the filters, separated by commas: vintage, beginner."),
            "description_ro": _("Optional. Without it, the pages in Romanian show the one in English."),
        }
        error_messages = {
            "name": {"required": _("Every instrument needs a name."), "max_length": _("Keep the name under 100 characters.")},
            "description": {"required": _("Write a description for the product page.")},
            "category": {"required": _("Choose its category."), "invalid_choice": _("Choose a category from the list.")},
            "brand": {"required": _("Choose its brand."), "invalid_choice": _("Choose a brand from the list.")},
            "distributor": {"invalid_choice": _("Choose a distributor from the list.")},
            "condition": {"invalid_choice": _("Condition is new, used or refurbished.")},
            "stock": {"required": _("Type how many are in the shop, even if 0."), "invalid": _("Write a whole number.")},
        }

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        self.fields["pret_achizitie"].label = _("Purchase price (%(moneda)s)") % {"moneda": monede.simbol()}
        # Two functions defined outside the form, applied in this order: first the links check
        # (also used on the description), then the capitals check.
        self.fields["name"].validators = [fara_linkuri, fara_strigat]
        self.fields["description"].validators = [fara_linkuri]
        self.fields["description_ro"].validators = [fara_linkuri]
        # tags: a list typed as text; each tag is checked on its own, and its error starts with its number
        self.fields["tags"].error_messages["item_invalid"] = _("Tag %(nth)s:")
        self.fields["tags"].base_field.error_messages["max_length"] = _("a tag fits in 30 characters.")

    def clean_pret_achizitie(self):
        pret, moneda = self.cleaned_data["pret_achizitie"], monede.moneda_paginii()
        minim, maxim = PRET_ACHIZITIE[moneda]
        if not minim <= pret <= maxim:
            raise forms.ValidationError(_("A purchase price is between %(minim)s and %(maxim)s.") % {
                "minim": monede.scrie(minim, moneda), "maxim": monede.scrie(maxim, moneda),
            }, code="pret_achizitie")
        return pret

    def clean_adaos(self):
        adaos = self.cleaned_data["adaos"]
        if not 5 <= adaos <= 150:
            raise forms.ValidationError(_("The markup is between 5% and 150%."), code="adaos")
        return adaos

    def clean_stock(self):
        stoc = self.cleaned_data["stock"]
        if stoc > 200:
            raise forms.ValidationError(_("We don't keep more than 200 of one instrument."), code="stoc_mare")
        return stoc

    def clean(self):
        date_ = super().clean()
        # Two fields together: a second-hand instrument is sold with a smaller markup.
        stare, adaos = date_.get("condition"), date_.get("adaos")
        if stare and stare != Instrument.Condition.NEW and adaos is not None and adaos > 60:
            self.add_error("adaos", _("Used and refurbished instruments get a markup of 60% at most."))
        return date_

    def pret_vanzare(self):
        """The selling price, in lei, from the two extra inputs."""
        date_ = self.cleaned_data
        return la_9(monede.in_lei(date_["pret_achizitie"]) * (1 + Decimal(date_["adaos"]) / 100))



# =====================================================================================
# Lab 6: accounts
# =====================================================================================

# Django's help text for a new password is a list in HTML; the field template wants a sentence.
# It says what settings.AUTH_PASSWORD_VALIDATORS check.
AJUTOR_PAROLA = _("At least 8 characters, not only digits, not a common password, and not too close to your username or email.")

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
    "username": _("Username"),
    "first_name": _("Given name"),
    "last_name": _("Family name"),
    "email": _("Email"),
    "phone": _("Phone"),
    "country": _("Country"),
    "county": _("County"),
    "city": _("Town or city"),
    "street": _("Street address"),
    "primeste_oferte": _("Email me offers on the instruments I look at"),
}
MESAJE_UTILIZATOR = {
    "username": {
        "required": _("Choose a username."),
        "unique": _("That username is taken. Try another."),
        "max_length": _("A username fits in 150 characters."),
    },
    "first_name": {"required": _("Type your given name.")},
    "last_name": {"required": _("Type your family name.")},
    "email": {
        "required": _("Type your email: we send order updates there."),
        "invalid": _("This doesn't look like an email address."),
        "unique": _("There's already an account with this email. Log in instead?"),
    },
    "phone": {"required": _("Type a phone number, for the courier.")},
    "country": {"required": _("Type the country.")},
    "county": {"required": _("Type the county.")},
    "city": {"required": _("Type the town or city.")},
    "street": {"required": _("Type the street and number.")},
}


class ParteComunaCont(forms.Form):
    """What the sign-up form and the "Your details" form share: the optional details that go to
    the Profile table (they aren't columns of User, so they're declared here by hand), saving
    them, and the check of the county."""

    date_of_birth = forms.DateField(
        label=_("Date of birth"),
        required=False,
        widget=forms.DateInput(format=CALENDAR, attrs={"type": "date"}),
        validators=[data_nasterii_plauzibila],
        error_messages={"invalid": _("Choose the date from the calendar, or type it as YYYY-MM-DD.")},
    )
    level = forms.ChoiceField(
        label=_("How well do you play?"),
        required=False,
        choices=[("", _("Rather not say")), *Profile.Level.choices],
        error_messages={"invalid_choice": _("Pick a level from the list.")},
    )
    favorite_category = forms.ModelChoiceField(
        label=_("The instruments you like most"),
        required=False,
        queryset=Category.objects.all(),
        empty_label=_("None in particular"),
        error_messages={"invalid_choice": _("Pick a category from the list.")},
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
            raise forms.ValidationError(_("You can't use this username. Choose another one."), code="admin")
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
        parti = {"street": _("Type the street and number too, or leave the address empty."),
                 "city": _("Type the town or city too, or leave the address empty."),
                 "county": _("Type the county too, or leave the address empty."),
                 "country": _("Type the country too, or leave the address empty.")}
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
    form.fields["username"].help_text = _("Letters, digits and @ . + - _ only. You log in with it.")
    form.fields["phone"].help_text = _("For the courier: 0721 000 000, or + and the country code.")
    form.fields["phone"].widget.attrs.update({"type": "tel", "autocomplete": "tel"})
    form.fields["email"].widget.attrs["autocomplete"] = "email"
    if "street" in form.fields:  # sign-up only: "Your details" has the saved addresses instead
        form.fields["street"].widget.attrs["autocomplete"] = "street-address"
    form.fields["primeste_oferte"].help_text = _("Now and then, when there's a promotion on them. Every email has a link to stop them.")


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
        self.fields["password1"].label = _("Password")
        self.fields["password1"].help_text = AJUTOR_PAROLA
        self.fields["password2"].label = _("Password again")
        self.fields["password2"].help_text = _("The same password, to be sure there's no typo.")
        self.fields["password1"].error_messages["required"] = _("Choose a password.")
        self.fields["password2"].error_messages["required"] = _("Type the password again.")
        self.error_messages["password_mismatch"] = _("The two passwords are different.")
        if not self.is_bound:
            self.initial["country"] = str(_("Romania"))  # the model's default, in the page's language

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
        utilizator.limba = get_language()  # its emails are in the language it signed up in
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
        label=_("Keep me logged in for a day"),
        required=False,
        help_text=_("Unticked, you're logged out when you close the browser."),
    )

    error_messages = {
        "invalid_login": _("Wrong username or password. Both are case-sensitive."),
        "inactive": _("This account is switched off. Write to us through the contact page."),
        # lab 8: a moderator blocked it
        "blocat": _("Your account has been blocked by a moderator, so it can't log in. We emailed you about it; "
                  "to ask why, write to %(email)s."),
        # lab 7: the welcome email's link wasn't opened yet (the page offers to send it again)
        "neconfirmat": _("Confirm your email address first: open the link we sent to %(email)s when you signed up."),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["username"].label = _("Username")
        self.fields["password"].label = _("Password")
        self.fields["username"].error_messages["required"] = _("Type your username.")
        self.fields["password"].error_messages["required"] = _("Type your password.")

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
    nume, arond, domeniu = adresa.partition("@")
    return f"{nume[:1]}•••@{domeniu}" if domeniu else adresa


class ParolaForm(PasswordChangeForm):
    """Django's password change form: the old password, then the new one twice."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["old_password"].label = _("Current password")
        self.fields["new_password1"].label = _("New password")
        self.fields["new_password2"].label = _("New password again")
        self.fields["new_password1"].help_text = AJUTOR_PAROLA
        self.fields["old_password"].error_messages["required"] = _("Type the password you use now.")
        self.fields["new_password1"].error_messages["required"] = _("Choose a new password.")
        self.fields["new_password2"].error_messages["required"] = _("Type the new password again.")
        self.error_messages = {
            **self.error_messages,
            "password_incorrect": _("That isn't your current password."),
            "password_mismatch": _("The two new passwords are different."),
        }


class ParolaNouaForm(SetPasswordForm):
    """Only the new password, twice: for an account made with Google or GitHub, which has no
    password yet, and for the link in a "Forgot your password?" email."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.fields["new_password1"].label = _("New password")
        self.fields["new_password2"].label = _("New password again")
        self.fields["new_password1"].help_text = AJUTOR_PAROLA
        self.fields["new_password1"].error_messages["required"] = _("Choose a password.")
        self.fields["new_password2"].error_messages["required"] = _("Type the password again.")
        self.error_messages = {**self.error_messages, "password_mismatch": _("The two passwords are different.")}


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
        self.fields["email"].label = _("Your account's email address")
        self.fields["email"].error_messages = {
            "required": _("Type your email address."),
            "invalid": _("That isn't an email address. Check it for typos."),
        }
        if utilizator is not None and utilizator.is_authenticated:
            din_cont(self, {"email": (utilizator.email, "email")})

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        """Django's, sent as an EmailCuLogo, so its HTML has the logo like every other email, and in
        the account's language."""
        context = {**context, "logo": True}
        with translation.override(context["user"].limba):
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
    or the address in its details, or types a new one and can keep it. A card, saved or new, is paid
    on Stripe's page: the saved one picked here is filled in there. What the account already has
    (its name and phone) is filled in and locked (din_cont).

    However many addresses and cards an account has, the page stays the same length: it shows one
    of each, the chosen one, and "Change" opens a window with all of them (comanda_noua.html,
    js/comanda.js). adrese_salvate and carduri_salvate are those lists, adresa_aratata and
    card_aratat the ones on the page.
    """

    CURIER, RIDICARE = "curier", "ridicare"
    NOUA = "noua"  # "a new address", instead of a saved one
    CONT = "cont"  # the address in the account's own details ("Your details", or typed at sign-up)

    email = forms.EmailField(
        label=_("Email"),
        required=False,
        help_text=_("For the confirmation, and the updates on its way to you."),
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    livrare = forms.ChoiceField(
        label=_("Delivery"),
        choices=[(CURIER, _("By courier, to an address")), (RIDICARE, _("Collect it from the shop"))],
        widget=forms.RadioSelect,
        initial=CURIER,
    )
    adresa = forms.ChoiceField(label=_("Address"), required=False, widget=forms.RadioSelect)
    nume = forms.CharField(label=_("Full name"), max_length=150, required=False,
                           widget=forms.TextInput(attrs={"autocomplete": "name"}))
    telefon = forms.CharField(label=_("Phone"), max_length=20, required=False, validators=[telefon_valid],
                              help_text=_("The courier calls before coming."), widget=forms.TextInput(attrs={"autocomplete": "tel"}))
    strada = forms.CharField(label=_("Street and number"), max_length=120, required=False, validators=[strada_cu_numar],
                             help_text=_("Then the building and apartment, if there are any."),
                             widget=forms.TextInput(attrs={"autocomplete": "street-address"}))
    oras = forms.CharField(label=_("City or village"), max_length=60, required=False, validators=[majuscula_si_litere],
                           widget=forms.TextInput(attrs={"autocomplete": "address-level2"}))
    judet = forms.CharField(label=_("County"), max_length=60, required=False, help_text=_("Or București."),
                            widget=forms.TextInput(attrs={"autocomplete": "address-level1"}))
    salveaza = forms.BooleanField(label=_("Save this address to my account"), required=False, initial=True)
    # the values: a saved card ("card:pm_..."), a new card ("card"), or cash; set in __init__
    plata = forms.ChoiceField(label=_("Payment"), widget=forms.RadioSelect)

    def __init__(self, *args, utilizator, adrese=(), carduri=(), plata_card=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        self.utilizator = utilizator if utilizator.is_authenticated else None
        self.adrese = {str(a.pk): a for a in adrese}
        self.carduri = {f"card:{c['id']}": c for c in carduri}
        self.adresa_aleasa = None
        self.adresa_contului = False
        self.id_card = ""
        # what the page and its windows show: [{"valoare": what's sent, "titlu", "detaliu"}]
        self.adrese_salvate = []
        self.carduri_salvate = [
            {"valoare": valoare, "titlu": c["eticheta"], "detaliu": _("Expires %(data)s") % {"data": c["expira"]}}
            for valoare, c in self.carduri.items()
        ]

        if self.utilizator is None:
            self.fields["email"].required = True
            del self.fields["adresa"], self.fields["salveaza"]
        else:
            del self.fields["email"]
            if self.cont_are_adresa():
                u = self.utilizator
                self.adrese_salvate.append({"valoare": self.CONT, "titlu": _("Your address"),
                                            "detaliu": f"{u.get_full_name()}, {u.street}, {u.city}, {u.county}"})
            self.adrese_salvate += [
                {"valoare": valoare, "titlu": a.label, "detaliu": f"{a.full_name}, {a.street}, {a.city}, {a.county}"}
                for valoare, a in self.adrese.items()
            ]
            self.fields["adresa"].choices = [
                *((a["valoare"], a["titlu"]) for a in self.adrese_salvate), (self.NOUA, _("A new address")),
            ]
            implicita = next((valoare for valoare, a in self.adrese.items() if a.is_default), None)
            self.fields["adresa"].initial = (
                implicita or (self.adrese_salvate[0]["valoare"] if self.adrese_salvate else self.NOUA)
            )
            # who receives or collects it: the account's own name and phone, locked
            blocate = din_cont(self, {"nume": (utilizator.get_full_name(), "first_name"),
                                      "telefon": (utilizator.phone, "phone")})
            for nume in blocate:
                self.initial.pop(nume, None)  # a choice kept from before can't stand in for the account's value

        alegeri = []
        if plata_card:
            alegeri += [(c["valoare"], c["titlu"]) for c in self.carduri_salvate]
            alegeri.append((Order.Payment.CARD, _("A new card") if carduri else _("By card")))
        alegeri.append((Order.Payment.CASH_ON_DELIVERY, _("In cash, to the courier")))
        self.fields["plata"].choices = alegeri
        self.fields["plata"].initial = alegeri[0][0]

    # ---- what the page shows of the saved addresses and cards: one of each ----

    def _aratat(self, camp, salvate):
        """Of the saved ones, the one on the page: the chosen one, or (a new one is chosen, or cash)
        the one that would be chosen first."""
        if not salvate:
            return None
        ales, primul = str(self[camp].value() or ""), str(self.fields[camp].initial)
        dupa_valoare = {s["valoare"]: s for s in salvate}
        return dupa_valoare.get(ales) or dupa_valoare.get(primul) or salvate[0]

    @property
    def adresa_aratata(self):
        return self._aratat("adresa", self.adrese_salvate)

    @property
    def card_aratat(self):
        return self._aratat("plata", self.carduri_salvate)

    # ---- what was chosen ----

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
                self.add_error("adresa", _("Choose one of your addresses, or a new one."))
            else:
                lipsa = ["nume", "telefon", "strada", "oras", "judet"]
        else:
            lipsa = ["nume", "telefon"]  # for collecting it: whose it is, and a phone if we need to call
        for camp in lipsa:
            if not valori.get(camp) and camp not in self.errors:
                self.add_error(camp, _("Fill this in."))

        plata = valori.get("plata", "")
        if plata.startswith("card:"):
            self.id_card = plata.removeprefix("card:")
        if plata == Order.Payment.CASH_ON_DELIVERY and valori.get("livrare") == self.RIDICARE:
            # the same rule as the order_cash_needs_courier constraint in models.py
            self.add_error("plata", _("Cash is paid to the courier. To collect it from the shop, pay by card now."))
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
            livrare = (_("Delivery"), _("By courier, free"))
            unde = (_("Deliver to"), ", ".join([d["nume"], d["strada"], d["oras"], d["judet"], str(_("Romania"))]))
        else:
            livrare = (_("Delivery"), _("Collected from the shop"))
            unde = (_("Collected by"), d["nume"])
        plata = self.cleaned_data["plata"]
        if plata in self.carduri:
            cum = _("%(card)s, on Stripe's secure page, next") % {"card": self.carduri[plata]["eticheta"]}
        elif self.cu_cardul:
            cum = _("By card, on Stripe's secure page, next")
        else:
            cum = _("In cash, to the courier")
        return {
            "randuri": [livrare, unde, (_("Phone"), d["telefon"]), (_("Emails go to"), d["email"]), (_("Payment"), cum)],
            "cu_cardul": self.cu_cardul,
        }


class AdresaForm(forms.ModelForm):
    """A saved address, in the addresses' window on "Your details" (adresa.html)."""

    class Meta:
        model = Address
        fields = ["label", "full_name", "phone", "street", "city", "county", "is_default"]
        labels = {"full_name": _("Recipient's full name"), "street": _("Street and number"), "city": _("City or village"),
                  "is_default": _("Use it first at checkout")}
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
        ("changed_mind", _("I changed my mind")),
        ("not_as_expected", _("It isn't what I expected")),
        ("damaged", _("It arrived damaged")),
        ("wrong_item", _("It isn't what I ordered")),
        ("other", _("Another reason")),
    ]
    motiv = forms.ChoiceField(label=_("Why are you sending it back?"), choices=MOTIVE, widget=forms.RadioSelect,
                              error_messages={"required": _("Choose a reason.")})
    detalii = forms.CharField(label=_("Anything to add?"), required=False, max_length=150,
                              widget=forms.Textarea(attrs={"rows": 3}), help_text=_("Optional. It helps our workshop."))
    iban = forms.CharField(label=_("Your IBAN, for the refund"), required=False, max_length=42,
                           help_text=_("You paid in cash, so the money comes back by bank transfer."))

    def __init__(self, *args, cu_iban, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        if cu_iban:
            self.fields["iban"].required = True
            self.fields["iban"].error_messages["required"] = _("Add the IBAN of the account the refund goes to.")
        else:
            del self.fields["iban"]

    def clean_iban(self):
        iban = iban_curat(self.cleaned_data["iban"])
        iban_valid(iban)
        return iban

    def text_motiv(self):
        """The reason, as the order keeps it: in English, whatever the page's language, with the
        customer's words after it (Order.motiv_afisat shows it in the page's language)."""
        with translation.override("en"):
            motiv = str(dict(self.MOTIVE)[self.cleaned_data["motiv"]])
        detalii = self.cleaned_data.get("detalii", "").strip()
        return f"{motiv}: {detalii}"[:200] if detalii else motiv


class UrmarireForm(forms.Form):
    """"Track an order", for a guest: the order's number and the email it was placed with."""

    numar = forms.CharField(label=_("Order number"), max_length=30, help_text=_("It's in the confirmation email's subject."),
                            widget=forms.TextInput(attrs={"placeholder": "RES-4831-7059", "autocomplete": "off"}))
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    def __init__(self, *args, utilizator=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        if utilizator is not None and utilizator.is_authenticated:
            din_cont(self, {"email": (utilizator.email, "email")})

    def clean_numar(self):
        return numar_comanda_curat(self.cleaned_data["numar"])  # with or without RES and its hyphens


# =====================================================================================
# Lab 7, task 2: a promotion, emailed by category (promotii.py)
# =====================================================================================


class PromotieForm(forms.ModelForm):
    """/promotii: the promotion's name, how long it lasts, the email's subject and message, its
    categories (only those with an email template; all ticked at first), and who gets it."""

    zile = forms.IntegerField(
        label=_("How long it lasts, in days"),
        min_value=1,
        max_value=90,
        initial=7,
        help_text=_("It ends this many days from now, at this time of day."),
        error_messages={
            "required": _("Say how many days it lasts."),
            "min_value": _("A promotion lasts at least a day."),
            "max_value": _("At most 90 days: a longer one isn't a promotion any more."),
            "invalid": _("Write the days as a number, like 7."),
        },
    )

    class Meta:
        model = Promotie
        fields = ["nume", "subiect", "mesaj", "nume_ro", "subiect_ro", "mesaj_ro", "categorii", "vizualizari_minime"]
        labels = {
            "nume": _("Name of the promotion"),
            "subiect": _("Email subject"),
            "mesaj": _("Message"),
            "nume_ro": _("Name of the promotion, in Romanian"),
            "subiect_ro": _("Email subject, in Romanian"),
            "mesaj_ro": _("Message, in Romanian"),
            "categorii": _("For these categories"),
            "vizualizari_minime": _("Views needed"),
        }
        help_texts = {
            "nume": _("Shown in the emails, like: Winter setup week."),
            "mesaj": _("Goes into every email, after the greeting. Each category's template adds its own words around it."),
            "categorii": _("Only the categories with an email template are here. Each gets its own email."),
        }
        widgets = {
            "categorii": forms.CheckboxSelectMultiple,
            "mesaj": forms.Textarea(attrs={"rows": 5}),
            "mesaj_ro": forms.Textarea(attrs={"rows": 5}),
        }
        error_messages = {
            "nume": {"required": _("Give the promotion a name."), "max_length": _("Keep the name under 100 characters.")},
            "subiect": {"required": _("Write the email's subject."), "max_length": _("Keep the subject under 150 characters.")},
            "mesaj": {"required": _("Write the message."), "max_length": _("Keep the message under 2000 characters.")},
            "categorii": {"required": _("Tick at least one category."), "invalid_choice": _("That category has no email template.")},
            "vizualizari_minime": {"required": _("Say how many views are needed."), "invalid": _("Write a number, like 2.")},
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
        vizualizari.help_text = _(
            "Who gets it: the accounts that looked at at least this many instruments of the category, "
            "among the last %(pastrate)s each one looked at. From 1 to %(maxim)s."
        ) % {"pastrate": n, "maxim": n - 1}

    def clean_vizualizari_minime(self):
        numar = self.cleaned_data["vizualizari_minime"]
        n = settings.VIZUALIZARI_PASTRATE
        if not 1 <= numar < n:
            raise forms.ValidationError(
                _("Between 1 and %(maxim)s: each account keeps only its last %(pastrate)s views."),
                code="interval", params={"maxim": n - 1, "pastrate": n},
            )
        return numar
