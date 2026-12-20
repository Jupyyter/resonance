"""The shop's database: one class per entity in the diagram (docs/diagrama-bd.png).

Each class becomes a table, and each field a column. Django adds an "id" primary key to every
model, so the diagram's id attributes don't appear below. A ForeignKey is the "1" side of a
one-to-many relationship, seen from the "N" side; a ManyToManyField creates the join table itself.

Rules are checked in two places:
- by Django, before saving (the admin's forms run full_clean(): required fields, max_length,
  unique, email/URL format, choices, and the constraints below), which gives friendly messages;
- by PostgreSQL itself (NOT NULL, UNIQUE and the CHECK constraints), so even data that doesn't
  go through Django can't break them.

Two languages (docs/limbi.md). The texts people read here, the columns' names and the messages, are
in _(...): shown in the page's language, from locale/ro/LC_MESSAGES/django.po. What's typed into the
database has a Romanian twin where it's a sentence (description, description_ro), and
in_limba_paginii() picks the one for the page.
"""
import string
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.contrib.postgres.indexes import GinIndex
from django.db import models, transaction
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.utils.translation import get_language, gettext
from django.utils.translation import gettext_lazy as _

from . import monede
from .accesari import MetodeAccesare
from .icoane import ALEGERI as ICOANE_CATEGORII
from .validatori import (
    PREFIX_COMANDA,
    e_romania,
    finisaje_glb,
    judet_roman,
    majuscula_si_litere,
    model_glb,
    strada_cu_numar,
    telefon_valid,
)

HEX_COLOR = r"^#[0-9A-Fa-f]{6}$"


def in_limba_paginii(obiect, camp):
    """A column's text in the page's language: its Romanian twin (<camp>_ro) on the pages in
    Romanian, if it's filled in, otherwise the column itself, in English."""
    if get_language() == "ro":
        return getattr(obiect, f"{camp}_ro") or getattr(obiect, camp)
    return getattr(obiect, camp)


class Category(models.Model):
    """A group of instruments: electric guitars, basses, keyboards..."""

    name = models.CharField(
        _("name"),
        max_length=50,
        unique=True,
        error_messages={
            "unique": _("There's already a category with this name."),
            "blank": _("Give the category a name."),
        },
    )
    description = models.TextField(_("description"))
    # lab 11, task 8: the same two in Romanian, for the pages shown in Romanian; empty: the English one
    name_ro = models.CharField(_("name in Romanian"), max_length=50, blank=True)
    description_ro = models.TextField(_("description in Romanian"), blank=True)
    color = models.CharField(
        _("colour"),
        max_length=7,
        default="#2D6B5D",
        help_text=_("Hex colour used to style this category's pages, like #2D6B5D."),
    )
    icon = models.CharField(
        _("icon"),
        max_length=40,
        choices=ICOANE_CATEGORII,  # the icons in icoane.py, so every choice can be drawn
        default="music",
        help_text=_("The icon shown next to the category's name, in a circle of its colour."),
    )
    display_order = models.PositiveSmallIntegerField(
        _("display order"),
        default=0,
        help_text=_("Position in menus and lists. Lower numbers come first."),
    )

    class Meta:
        verbose_name = _("category")
        verbose_name_plural = _("categories")  # Django would write "categorys"
        ordering = ["display_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(color__regex=HEX_COLOR),
                name="category_color_hex",
                violation_error_message=_("The colour must be # followed by 6 hex digits, like #2D6B5D."),
            ),
        ]

    def __str__(self):
        return self.nume_local  # so the lists (the filters, the admin) are in the page's language too

    def get_absolute_url(self):
        """The category's own page: /categorii/<name>, the same address in both languages."""
        return reverse("instruments:categorie", args=[self.name])

    # lab 11, task 8: the name and description in the page's language ({{ c.nume_local }})
    @property
    def nume_local(self):
        return in_limba_paginii(self, "name")

    @property
    def descriere_locala(self):
        return in_limba_paginii(self, "description")


class Brand(models.Model):
    """The company that makes an instrument."""

    name = models.CharField(
        _("name"),
        max_length=60,
        unique=True,
        error_messages={"unique": _("This brand already exists.")},
    )
    country = models.CharField(_("country"), max_length=60)
    # null=True: the column may hold NULL ("we don't know"). blank=True: the admin form may be empty.
    website = models.URLField(
        _("website"),
        null=True,
        blank=True,
        error_messages={"invalid": _("Enter the full address, starting with https://.")},
    )
    founded_year = models.PositiveSmallIntegerField(
        _("founded in"),
        null=True,
        blank=True,
        help_text=_("Leave empty if you don't know it."),
    )

    class Meta:
        verbose_name = _("brand")
        verbose_name_plural = _("brands")
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(founded_year__isnull=True) | Q(founded_year__gte=1600),
                name="brand_founded_after_1600",
                violation_error_message=_("The founding year must be 1600 or later."),
            ),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        """The brand's own page: /branduri/<id> (lab 9: a page for each model in the sitemap)."""
        return reverse("instruments:brand", args=[self.id])


class Distributor(models.Model):
    """A partner company the shop buys new instruments from."""

    name = models.CharField(_("name"), max_length=80, unique=True)
    email = models.EmailField(
        _("email"),
        unique=True,
        error_messages={
            "invalid": _("This isn't a valid email address."),
            "unique": _("Another distributor already uses this email address."),
        },
    )
    phone = models.CharField(
        _("phone"),
        max_length=20,
        null=True,
        blank=True,
        help_text=_("With the country code, like +40 21 000 1234."),
    )

    class Meta:
        verbose_name = _("distributor")
        verbose_name_plural = _("distributors")
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(phone__isnull=True) | Q(phone__regex=r"^\+?[0-9 ]{7,20}$"),
                name="distributor_phone_digits",
                violation_error_message=_("A phone number has only digits and spaces, with an optional + in front."),
            ),
        ]

    def __str__(self):
        return self.name


class Service(models.Model):
    """An extra the shop offers with an instrument: a setup, fret work, a rental..."""

    name = models.CharField(_("name"), max_length=60, unique=True)
    description = models.TextField(_("description"), blank=True, default="")
    name_ro = models.CharField(_("name in Romanian"), max_length=60, blank=True, default="")
    description_ro = models.TextField(_("description in Romanian"), blank=True, default="")
    price = models.DecimalField(
        _("price"),
        max_digits=8,
        decimal_places=2,
        help_text=_("In lei. For rentals, the price per day."),
    )
    duration_days = models.PositiveSmallIntegerField(
        _("duration (days)"),
        default=1,
        help_text=_("Working days the workshop needs. For rentals, the shortest rental."),
    )
    available = models.BooleanField(_("available"), default=True)

    class Meta:
        verbose_name = _("service")
        verbose_name_plural = _("services")
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="service_price_not_negative",
                violation_error_message=_("A price can't be negative."),
            ),
            models.CheckConstraint(
                condition=Q(duration_days__gte=1) & Q(duration_days__lte=60),
                name="service_duration_1_to_60_days",
                violation_error_message=_("The duration must be between 1 and 60 days."),
            ),
        ]

    def __str__(self):
        return self.nume_local

    @property
    def nume_local(self):
        return in_limba_paginii(self, "name")

    @property
    def descriere_locala(self):
        return in_limba_paginii(self, "description")


class Instrument(models.Model):
    """The product the shop sells."""

    class Condition(models.TextChoices):
        # value stored in the database, label shown to people
        NEW = "new", _("New")
        USED = "used", _("Used")
        REFURBISHED = "refurbished", _("Refurbished")

    name = models.CharField(
        _("name"),
        max_length=100,
        error_messages={
            "blank": _("Every instrument needs a name."),
            "max_length": _("Keep the name under 100 characters; put the rest in the description."),
        },
    )
    description = models.TextField(_("description"))
    # db_default: also for rows added with plain SQL that don't name it, like the 3D model's columns below
    description_ro = models.TextField(
        _("description in Romanian"),
        blank=True,
        default="",
        db_default="",
        help_text=_("Shown on the pages in Romanian. Empty: the English description."),
    )
    price = models.DecimalField(
        _("price"),
        max_digits=9,
        decimal_places=2,
        help_text=_("In lei, VAT included."),
        error_messages={"null": _("Every instrument needs a price.")},
    )
    stock = models.PositiveIntegerField(_("stock"), default=0)
    condition = models.CharField(_("condition"), max_length=12, choices=Condition.choices, default=Condition.NEW)
    left_handed = models.BooleanField(
        _("left-handed"),
        default=False,
        help_text=_("Tick it for guitars and basses built for left-handed players."),
    )
    weight_kg = models.FloatField(_("weight (kg)"), null=True, blank=True, help_text=_("Without the case. Leave empty if unknown."))
    # default=timezone.now (no brackets): Django calls it at each new instrument, so the default is
    # the moment it's added. With brackets it would be the moment the server started, for all of them.
    date_added = models.DateTimeField(_("date added"), default=timezone.now)
    materials = ArrayField(
        models.CharField(max_length=30),
        verbose_name=_("materials"),
        default=list,
        blank=True,
        help_text=_("Separate them with commas, like: alder, maple, rosewood."),
    )
    image = models.ImageField(_("image"), upload_to="instrumente/", null=True, blank=True)
    # The 3D model on the product page. A FileField stores only the file's path, like
    # "modele3d/chitara-electrica.glb"; the file itself goes in media/, like the photos.
    # default: the value for rows made by Django; db_default: the same, written into the table
    # itself, for rows added with plain SQL (date_exemplu/inserturi_instrumente.sql) that don't
    # name these columns. Without it, PostgreSQL would refuse them: the column can't be NULL.
    model_3d = models.FileField(
        _("3D model"),
        upload_to="modele3d/",
        blank=True,
        default="",
        db_default="",
        validators=[FileExtensionValidator(["glb"], _("Upload a .glb file (glTF binary).")), model_glb],
        help_text=_("A .glb file (glTF binary), at most 20 MB. People can turn it around on the product page."),
    )
    model_3d_credit = models.CharField(
        _("3D model credit"),
        max_length=200,
        blank=True,
        default="",
        db_default="",
        help_text=_("Who made the model, if its licence asks to be credited, like: Ana Pop, CC BY 4.0. Shown under the model."),
    )
    # One .glb can hold several finishes of the same instrument (glTF "material variants"): the
    # shape once, a few materials, and which part takes which. This says which one to show.
    model_3d_variant = models.CharField(
        _("3D model finish"),
        max_length=50,
        blank=True,
        default="",
        db_default="",
        help_text=_("If the model comes in several finishes, the one this instrument has, like: Ocean Blue. "
        "Empty: the model's first one."),
    )
    tags = ArrayField(
        models.CharField(max_length=30),
        verbose_name=_("tags"),
        default=list,
        blank=True,
        help_text=_("Keywords for filtering on the shop's pages, separated by commas, like: vintage, beginner."),
    )

    category = models.ForeignKey(Category, verbose_name=_("category"), on_delete=models.PROTECT, related_name="instruments")
    brand = models.ForeignKey(Brand, verbose_name=_("brand"), on_delete=models.PROTECT, related_name="instruments")
    distributor = models.ForeignKey(
        Distributor,
        verbose_name=_("distributor"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="instruments",
        help_text=_("Required for new instruments. Leave empty for used and trade-in ones."),
    )
    services = models.ManyToManyField(
        Service,
        verbose_name=_("services"),
        blank=True,
        related_name="instruments",
        help_text=_("Services a buyer can add to this instrument."),
    )

    class Meta:
        verbose_name = _("instrument")
        verbose_name_plural = _("instruments")
        ordering = ["-date_added"]  # newest first
        indexes = [
            # columns the shop will search, filter and sort by (labs 4 and 5)
            models.Index(fields=["name"], name="instrument_name_idx"),
            models.Index(fields=["price"], name="instrument_price_idx"),
            models.Index(fields=["condition"], name="instrument_condition_idx"),
            models.Index(fields=["-date_added"], name="instrument_date_added_idx"),
            # a GIN index looks inside arrays: it serves "tags contain all of these" filters
            GinIndex(fields=["tags"], name="instrument_tags_gin"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gt=0),
                name="instrument_price_positive",
                violation_error_message=_("The price must be greater than 0."),
            ),
            models.CheckConstraint(
                condition=Q(weight_kg__isnull=True) | (Q(weight_kg__gt=0) & Q(weight_kg__lt=200)),
                name="instrument_weight_realistic",
                violation_error_message=_("The weight must be between 0 and 200 kg."),
            ),
            models.CheckConstraint(
                # a used or refurbished instrument is one of a kind
                condition=Q(condition="new") | Q(stock__lte=1),
                name="instrument_used_is_single",
                violation_error_message=_("A used or refurbished instrument is one of a kind: stock 0 or 1."),
            ),
            models.CheckConstraint(
                # ~Q(...) means "not": either it isn't new, or it has a distributor
                condition=~Q(condition="new") | Q(distributor__isnull=False),
                name="instrument_new_has_distributor",
                violation_error_message=_("A new instrument needs the distributor it came from."),
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        # run by full_clean(), before saving from the admin: tags in lowercase, without repeats,
        # so a filter for "vintage" also finds a tag typed as "Vintage "
        self.tags = list(dict.fromkeys(t.strip().lower() for t in self.tags if t.strip()))
        # a finish the model doesn't have would quietly show the first one instead: say so here
        if self.model_3d_variant:
            if not self.model_3d:
                raise ValidationError({"model_3d_variant": _("Upload a 3D model first, or leave this empty.")})
            finisaje = finisaje_glb(self.model_3d)
            if self.model_3d_variant not in finisaje:
                raise ValidationError({"model_3d_variant": (
                    _("This model's finishes are: %(finisaje)s.") % {"finisaje": ", ".join(finisaje)} if finisaje
                    else _("This model has a single finish: leave this empty.")
                )})

    def get_absolute_url(self):
        """The instrument's own page: /produse/<id>. Templates and the admin's "View on site" use it."""
        return reverse("instruments:produs", args=[self.id])

    @property
    def descriere_locala(self):
        return in_limba_paginii(self, "description")

    @property
    def out_of_stock(self):
        return self.stock == 0

    @property
    def limited_stock(self):
        """Still in stock, but fewer than settings.STOC_MIN."""
        return 0 < self.stock < settings.STOC_MIN


class InstrumentPicture(models.Model):
    """One more picture of an instrument, for the gallery on its page: the front, the back, a
    close-up of the headstock.

    The main picture, the one on the cards, stays Instrument.image; these come after it, lowest
    position first. on_delete=CASCADE deletes them together with their instrument.
    """

    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="pictures")
    image = models.ImageField(_("image"), upload_to="instrumente/")
    caption = models.CharField(
        _("caption"),
        max_length=60,
        blank=True,
        default="",
        help_text=_("What the picture shows, like: Headstock. Screen readers read it out."),
    )
    caption_ro = models.CharField(_("caption in Romanian"), max_length=60, blank=True, default="")
    position = models.PositiveSmallIntegerField(_("position"), default=1, help_text=_("Lower numbers come first in the gallery."))

    class Meta:
        verbose_name = _("picture")
        verbose_name_plural = _("pictures")
        ordering = ["instrument", "position", "id"]

    def __str__(self):
        return f"{self.instrument}: {self.eticheta or self.image.name}"

    @property
    def eticheta(self):
        return in_limba_paginii(self, "caption")


class Recording(models.Model):
    """A sound sample of an instrument (the weak entity).

    It belongs to exactly one instrument and is numbered within it: recording 2 of a guitar.
    The pair (instrument, number) identifies it, so it must be unique; on_delete=CASCADE deletes
    the recordings together with their instrument. Django still adds its own id column, because
    the admin can't work with a key made of two columns.
    """

    class Sound(models.TextChoices):
        CLEAN = "clean", _("Clean")
        AMPLIFIED = "amplified", _("Amplified")
        EFFECTS = "effects", _("With effects")

    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="recordings")
    number = models.PositiveSmallIntegerField(
        _("number"),
        help_text=_("1 for the instrument's first recording, 2 for its second, and so on."),
    )
    title = models.CharField(_("title"), max_length=80, error_messages={"blank": _("Give the recording a title.")})
    title_ro = models.CharField(_("title in Romanian"), max_length=80, blank=True, default="")
    audio_file = models.FileField(_("audio file"), upload_to="inregistrari/", help_text=_("A WAV, MP3 or OGG file."))
    duration_s = models.PositiveSmallIntegerField(_("duration (s)"), help_text=_("Length in seconds."))
    sound = models.CharField(_("sound"), max_length=10, choices=Sound.choices, default=Sound.CLEAN)

    class Meta:
        verbose_name = _("recording")
        verbose_name_plural = _("recordings")
        ordering = ["instrument", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["instrument", "number"],
                name="recording_number_unique_per_instrument",
                violation_error_message=_("This instrument already has a recording with this number."),
            ),
            models.CheckConstraint(
                condition=Q(number__gte=1),
                name="recording_number_from_1",
                violation_error_message=_("Recordings are numbered from 1."),
            ),
            models.CheckConstraint(
                condition=Q(duration_s__gte=1) & Q(duration_s__lte=600),
                name="recording_duration_1s_to_10min",
                violation_error_message=_("A recording lasts between 1 second and 10 minutes."),
            ),
        ]

    def __str__(self):
        return f"{self.instrument}: {self.number}. {self.titlu_local}"

    @property
    def titlu_local(self):
        return in_limba_paginii(self, "title")


# ---------- The contact form (lab 5) ----------


class Department(models.Model):
    """Who in the shop a contact message goes to. Its slug names its folder in Mesaje_nerezolvate."""

    name = models.CharField(_("name"), max_length=60, unique=True, error_messages={"unique": _("This department already exists.")})
    name_ro = models.CharField(_("name in Romanian"), max_length=60, blank=True, default="")
    slug = models.SlugField(
        _("slug"),
        max_length=60,
        unique=True,
        help_text=_("Lowercase letters, digits and hyphens. Names the department's message folder and its address in /mesaje."),
    )
    # Lab 6: who leads it. "Employee" in quotes, because that class comes further down the file.
    head = models.ForeignKey(
        "Employee",
        verbose_name=_("head of the department"),
        on_delete=models.SET_NULL,  # if the head leaves, the department stays, without a head
        null=True,
        blank=True,
        related_name="departments_led",
        help_text=_("Someone who works in this department. Can stay empty."),
    )

    class Meta:
        verbose_name = _("department")
        verbose_name_plural = _("departments")
        ordering = ["name"]

    def __str__(self):
        return self.nume_local

    @property
    def nume_local(self):
        return in_limba_paginii(self, "name")

    def clean(self):
        # The head must be one of the department's own employees.
        if self.head_id and self.head.department_id != self.pk:
            raise ValidationError({"head": _("%(angajat)s works in %(departament)s, not in this department.") % {
                "angajat": self.head, "departament": self.head.department,
            }})


class MessageType(models.Model):
    """A kind of contact message: complaint, question, review, request, appointment.

    departments is a many-to-many relationship, so Django creates the link table
    (instruments_messagetype_departments) between message types and departments.
    """

    code = models.SlugField(_("code"), max_length=20, unique=True, help_text=_("The value the contact form sends, like review."))
    name = models.CharField(_("name"), max_length=40)
    name_ro = models.CharField(_("name in Romanian"), max_length=40, blank=True, default="")
    min_days = models.PositiveSmallIntegerField(
        _("minimum days"),
        help_text=_("The fewest days a sender may choose to wait for an answer to this kind of message.")
    )
    color = models.CharField(_("colour"), max_length=7, default="#2D6B5D", help_text=_("Hex colour that marks these messages in /mesaje."))
    icon = models.CharField(_("icon"), max_length=40, default="envelope", help_text=_("Name of a Font Awesome icon, like star."))
    departments = models.ManyToManyField(Department, verbose_name=_("departments"), related_name="message_types")

    class Meta:
        verbose_name = _("message type")
        verbose_name_plural = _("message types")
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(min_days__gte=1) & Q(min_days__lte=30),
                name="messagetype_min_days_1_to_30",
                violation_error_message=_("The minimum wait is between 1 and 30 days."),
            ),
        ]

    def __str__(self):
        return self.nume_local

    @property
    def nume_local(self):
        return in_limba_paginii(self, "name")


# =====================================================================================
# Lab 6: users, their orders and what they write about instruments
# =====================================================================================


# Random codes in the emails' links (confirming the email, unlocking an account): letters and digits
LITERE_SI_CIFRE = string.ascii_letters + string.digits


def cod_aleator():
    """32 random letters and digits: 62^32 possibilities, so nobody can guess one."""
    return get_random_string(32, LITERE_SI_CIFRE)


def numar_de_comanda():
    """An order's number, like RES-4831-7059: the shop's letters, then eight random digits in two
    groups, short enough to read over the phone. Random, not counted (1, 2, 3...), so it tells
    nobody how many orders the shop has, or which number the next one gets. The database keeps
    them unique (Order.numar); Order.save() asks for another if one is taken already."""
    cifre = get_random_string(8, string.digits)
    return f"{PREFIX_COMANDA}-{cifre[:4]}-{cifre[4:]}"


class UtilizatorManager(UserManager):
    """Django's manager for users, with one change: an account made in code (createsuperuser, the
    shell, a management command, the tests) starts with its email confirmed. Only the sign-up form
    asks people to confirm it (lab 7), because only there could anyone type someone else's email."""

    def _create_user_object(self, username, email, password, **extra_fields):
        extra_fields.setdefault("email_confirmat", True)
        return super()._create_user_object(username, email, password, **extra_fields)


class User(AbstractUser):
    """The site's account. settings.AUTH_USER_MODEL points Django to it instead of its own User.

    AbstractUser already has id, username, first_name, last_name, email, password (stored as a
    salted hash, never as typed), is_staff, is_superuser, is_active, last_login and date_joined.
    Added here: the delivery details, which every account has. The optional details live in
    Profile, and only for the users who fill them in. Then what labs 7 and 8 add: confirming the
    email, the suspension after failed logins, and the block a moderator can put on an account.
    """

    objects = UtilizatorManager()

    # AbstractUser's email may be empty and repeated; an account here needs its own.
    email = models.EmailField(
        _("email"),
        unique=True,
        error_messages={"unique": _("There's already an account with this email.")},
    )
    # The delivery details are optional: sign-up asks only for a username, an email and a password,
    # and checkout asks for a phone and an address when an order needs them. When filled in,
    # each is checked (validatori.py). The country starts as Romania, where the shop delivers.
    phone = models.CharField(_("phone"), max_length=20, blank=True, validators=[telefon_valid])
    country = models.CharField(_("country"), max_length=60, blank=True, default="Romania", validators=[majuscula_si_litere])
    county = models.CharField(
        _("county"),
        max_length=60,
        blank=True,
        validators=[majuscula_si_litere],
        help_text=_("For Romania, the county, or București. Elsewhere, the region or state."),
    )
    city = models.CharField(_("city"), max_length=60, blank=True, validators=[majuscula_si_litere])
    street = models.CharField(
        _("street"),
        max_length=120,
        blank=True,
        validators=[strada_cu_numar],
        help_text=_("Street and number, then the building and apartment if there are any."),
    )
    # Sign in with Google: Google's permanent id for the person (the "sub" in its token). Empty for
    # accounts that never used Google. null, not "", so that unique only compares filled-in ids.
    google_id = models.CharField(_("Google id"), max_length=255, unique=True, null=True, blank=True, editable=False)
    # Sign in with GitHub: GitHub's permanent id for the person (a number; their login can change).
    github_id = models.CharField(_("GitHub id"), max_length=255, unique=True, null=True, blank=True, editable=False)
    # Card payments: the customer's id on Stripe (cus_...), made at their first card payment. The
    # cards they save are kept by Stripe under it, never here.
    stripe_customer = models.CharField(_("Stripe customer"), max_length=255, blank=True, default="", db_default="", editable=False)

    # ---------- Lab 7: confirming the email ----------
    # The code in the confirmation link (/confirma_mail/<cod>), made at sign-up. Empty for accounts
    # made before this existed, and for those made with Google or GitHub, which check the email
    # themselves. It stays after the email is confirmed, so opening the link again can say so.
    cod = models.CharField(_("confirmation code"), max_length=100, unique=True, null=True, blank=True, editable=False)
    email_confirmat = models.BooleanField(
        _("email confirmed"), default=False,
        help_text=_("Until it is, the account can't log in with its password."),
    )
    # The link works for settings.CONFIRMARE_EMAIL_ORE hours from here; asking again makes a new one.
    cod_generat_la = models.DateTimeField(_("code made at"), null=True, blank=True, editable=False)
    # The language of its emails, also of those sent with no page open (the newsletter, a delivery's
    # steps): the one the site was in when the account was made, then the last one chosen in the
    # footer. A browser that hasn't chosen one gets the site in it too (middleware.LimbaMiddleware).
    limba = models.CharField(
        _("language"), max_length=2, choices=settings.LANGUAGES, default="en", db_default="en",
        help_text=_("The language of the emails it gets: the last one chosen in the site's footer."),
    )
    # Promotions by email (lab 7) go only to accounts that want them; every one has a link to stop them.
    primeste_oferte = models.BooleanField(
        _("email me offers"), default=True,
        help_text=_("Offers on the kinds of instruments the account looks at, by email."),
    )

    # ---------- Lab 7: too many failed logins ----------
    # Suspended until this moment (settings.LOGIN_SUSPENDARE_MINUTE after the attempt that went over
    # the limit). Lifted at the first login attempt after it, or by the link in the unlock email.
    suspendat_pana_la = models.DateTimeField(_("suspended until"), null=True, blank=True)
    # The unlock email's code: used once, and useless once the suspension is over.
    cod_deblocare = models.CharField(_("unlock code"), max_length=100, unique=True, null=True, blank=True, editable=False)
    cod_deblocare_trimis_la = models.DateTimeField(_("unlock email sent at"), null=True, blank=True, editable=False)

    # ---------- Lab 8: blocked by a moderator ----------
    # A blocked account can't log in at all, until a moderator unblocks it. data_blocarii is set
    # by save(), never typed: the moment it was blocked, or empty when it isn't.
    blocat = models.BooleanField(_("blocked"), default=False, help_text=_("A blocked account can't log in. It's told by email."))
    # Lab 9, task 5: the daily task (taskuri.marcheaza_date_lipsa) sets the flag when the account
    # is missing an important detail (settings.DATE_IMPORTANTE) and NZL days have passed since the
    # last notice; the next page the user opens shows the message and lowers it
    # (middleware.DateLipsaMiddleware). The date is when it was last set: the NZL days count from it.
    date_lipsa_de_aratat = models.BooleanField(_("missing details to show"), default=False, editable=False)
    date_lipsa_anuntate_la = models.DateTimeField(_("missing details last shown"), null=True, blank=True, editable=False)
    data_blocarii = models.DateTimeField(_("blocked on"), null=True, blank=True, editable=False)

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["username"]
        # Lab 8: what moderators can do besides seeing and editing a few fields (admin.py)
        permissions = [("blocheaza_utilizatori", "Can block and unblock users")]

    @classmethod
    def from_db(cls, db, field_names, values):
        utilizator = super().from_db(db, field_names, values)
        # whether it was blocked when read: save() emails the person when that changes
        if "blocat" in field_names:
            utilizator._blocat_initial = values[field_names.index("blocat")]
        return utilizator

    def refresh_from_db(self, *args, **kwargs):
        super().refresh_from_db(*args, **kwargs)
        self._blocat_initial = self.blocat  # read again: what save() compares with

    def save(self, *args, **kwargs):
        if self.blocat and self.data_blocarii is None:
            self.data_blocarii = timezone.now()
        elif not self.blocat:
            self.data_blocarii = None
        campuri = kwargs.get("update_fields")
        if campuri is not None and "blocat" in campuri:
            kwargs["update_fields"] = {*campuri, "data_blocarii"}
        inainte = getattr(self, "_blocat_initial", False if self._state.adding else self.blocat)
        super().save(*args, **kwargs)
        if inainte != self.blocat:
            from . import emailuri  # emailuri needs the models, so it's imported only when needed

            anunta = emailuri.cont_blocat if self.blocat else emailuri.cont_deblocat
            transaction.on_commit(lambda: anunta(self))  # only once the change is really saved
        self._blocat_initial = self.blocat

    # ---------- confirming the email ----------

    def cod_nou(self):
        """A new confirmation code, valid from now. The caller saves the account."""
        self.cod = cod_aleator()
        self.cod_generat_la = timezone.now()

    @property
    def cod_expirat(self):
        valabil = timedelta(hours=settings.CONFIRMARE_EMAIL_ORE)
        return self.cod_generat_la is None or timezone.now() - self.cod_generat_la > valabil

    # ---------- suspended ----------

    @property
    def suspendat(self):
        return self.suspendat_pana_la is not None and self.suspendat_pana_la > timezone.now()

    def clean(self):
        super().clean()
        # Django lowercases only the part after @; the whole address, so Ana@ and ana@ are one account
        self.email = self.email.lower()
        # In Romania, the county must be a real one, and is stored spelled properly.
        if self.county and e_romania(self.country):
            try:
                self.county = judet_roman(self.county)
            except ValidationError as eroare:
                raise ValidationError({"county": eroare})

    def adresa(self):
        return ", ".join(p for p in (self.street, self.city, self.county, self.country) if p)


class Address(models.Model):
    """A delivery address saved in an account: home, work, a parent's... At checkout the account
    picks one instead of typing it again. One of them is the default, chosen first.

    The shop delivers in Romania, so there's no country: the county is checked against the list.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("user"), on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(_("label"), max_length=30, help_text=_("A name for it, like Home or Work."))
    full_name = models.CharField(_("recipient"), max_length=150, help_text=_("Who receives the parcel."))
    phone = models.CharField(_("phone"), max_length=20, validators=[telefon_valid], help_text=_("For the courier."))
    street = models.CharField(
        _("street"),
        max_length=120,
        validators=[strada_cu_numar],
        help_text=_("Street and number, then the building and apartment if there are any."),
    )
    city = models.CharField(_("city"), max_length=60, validators=[majuscula_si_litere])
    county = models.CharField(_("county"), max_length=60, help_text=_("The county, or București."))
    is_default = models.BooleanField(_("default"), default=False)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("address")
        verbose_name_plural = _("addresses")
        ordering = ["-is_default", "label"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default=True),
                name="address_one_default_per_user",
                violation_error_message=_("An account has one default address."),
            ),
        ]

    def __str__(self):
        return f"{self.label}: {self.street}, {self.city}"

    def clean(self):
        if self.county:
            try:
                self.county = judet_roman(self.county)
            except ValidationError as eroare:
                raise ValidationError({"county": eroare})

    def text(self):
        """The address as it's written on the parcel, one line each."""
        return "\n".join([self.full_name, self.street, f"{self.city}, {self.county}", gettext("Romania"), self.phone])


class Profile(models.Model):
    """The optional details of an account. A user has a row here only if they filled in at least
    one of these, so the table has no rows full of empty values.

    primary_key=True on the one-to-one: the profile's id is its user's id, so a user can't have two.
    """

    class Level(models.TextChoices):
        BEGINNER = "beginner", _("Beginner")
        INTERMEDIATE = "intermediate", _("Intermediate")
        ADVANCED = "advanced", _("Advanced")
        PROFESSIONAL = "professional", _("Professional")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, verbose_name=_("user"), on_delete=models.CASCADE, primary_key=True, related_name="profile")
    date_of_birth = models.DateField(_("date of birth"), null=True, blank=True)
    level = models.CharField(
        _("level"),
        max_length=12,
        choices=Level.choices,
        blank=True,
        help_text=_("How well the user plays, so the shop can suggest instruments that fit."),
    )
    favorite_category = models.ForeignKey(
        Category,
        verbose_name=_("favorite category"),
        on_delete=models.SET_NULL,  # deleting a category doesn't delete profiles
        null=True,
        blank=True,
        related_name="fans",
    )

    class Meta:
        verbose_name = _("profile")
        verbose_name_plural = _("profiles")

    def __str__(self):
        return _("Profile of %(cont)s") % {"cont": self.user}


class Employee(models.Model):
    """A user who works for the shop. Only what being an employee adds: the name, email and the
    rest are in the user's own row, reached through the one-to-one link."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name=_("user"), on_delete=models.CASCADE, primary_key=True, related_name="employee"
    )
    department = models.ForeignKey(
        Department,
        verbose_name=_("department"),
        on_delete=models.PROTECT,  # a department with employees can't be deleted
        related_name="employees",
    )
    job_title = models.CharField(_("job title"), max_length=80)
    hired_on = models.DateField(_("hired on"), default=timezone.localdate)
    salary = models.DecimalField(_("salary"), max_digits=8, decimal_places=2, help_text=_("Gross, in lei per month."))

    class Meta:
        verbose_name = _("employee")
        verbose_name_plural = _("employees")
        ordering = ["department", "user__last_name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(salary__gt=0),
                name="employee_salary_positive",
                violation_error_message=_("The salary must be more than 0."),
            ),
        ]

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class Order(models.Model):
    """An order: who placed it, how it's delivered and paid, where it is now, and, if it came back,
    its return and refund.

    Customers know it by its number (numar, RES-4831-7059): on its page, in its emails, on the
    invoice. The id (1, 2, 3...) stays the database's own; nobody sees it.

    An order placed with an account is in that account's history (user). A guest's order has no
    user, only the email address: its link, with the secret code in it, is how the guest reaches
    it again. Every order that went through the checkout has the email, so its updates go somewhere.

    On the site's lab version (versiuni.py), "Buy" places the order straight from the cart, and asks
    nothing: no address, no payment (payment_method is "unspecified"; fara_detalii), and for a
    visitor without an account, no name and no email either.

    products is a many-to-many relationship through OrderItem: an order has several instruments,
    an instrument is in several orders, and each pair also has a quantity and a price.
    """

    class Status(models.TextChoices):
        PLACED = "placed", _("Waiting for payment")  # card orders, until Stripe confirms the payment
        PROCESSING = "processing", _("Being prepared")  # confirmed: paid by card, or cash on delivery
        SHIPPED = "shipped", _("On its way")
        READY = "ready", _("Ready to collect")  # collected from the shop
        DELIVERED = "delivered", _("Delivered")
        RETURNING = "returning", _("Being returned")
        CANCELLED = "cancelled", _("Cancelled")
        REFUNDED = "refunded", _("Refunded")

    class Payment(models.TextChoices):
        CARD = "card", _("Card")
        CASH_ON_DELIVERY = "cash_on_delivery", _("Cash on delivery")
        BANK_TRANSFER = "bank_transfer", _("Bank transfer")
        UNSPECIFIED = "unspecified", _("Not chosen")  # placed straight from the cart, on the lab version

    class Currency(models.TextChoices):
        LEI = monede.LEI, _("lei")
        EURO = monede.EURO, _("euro")

    # made by save(), never typed
    numar = models.CharField(_("order number"), max_length=20, unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        on_delete=models.PROTECT,  # orders are kept for the accounts: a user with orders can't be deleted
        null=True,
        blank=True,
        related_name="orders",
        help_text=_("Empty for a guest's order."),
    )
    email = models.EmailField(
        _("email"),
        blank=True,  # only for a visitor's order from the lab version: the order_has_email rule, below
        help_text=_("Where the order's emails go: the account's address, or the one the guest typed."),
    )
    # The secret in the order's own link (/comanda/<cod>), sent in its emails. 122 random bits: nobody
    # can guess another order's link. The number isn't a secret (it's on the invoice), and opens nothing.
    cod = models.UUIDField(_("secret link's code"), default=uuid.uuid4, unique=True, editable=False)
    placed_at = models.DateTimeField(_("placed at"), default=timezone.now)
    # the site's language when it was placed: its emails and its invoice are in it
    limba = models.CharField(_("language"), max_length=2, choices=settings.LANGUAGES, default="en", db_default="en")
    # The currency it was placed in, the one its lines' unit_price is in (monede.py): what was paid, and
    # what a refund gives back. It never changes, whatever language the order is looked at in.
    moneda = models.CharField(
        _("currency"), max_length=3, choices=Currency.choices, default=Currency.LEI, db_default=Currency.LEI,
        help_text=_("Its prices are in this currency."),
    )
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PLACED)
    by_courier = models.BooleanField(_("by courier"), default=True, help_text=_("Unticked: collected from the shop."))
    payment_method = models.CharField(_("payment method"), max_length=16, choices=Payment.choices, default=Payment.CARD)
    full_name = models.CharField(_("customer's name"), max_length=150, blank=True)
    phone = models.CharField(_("phone"), max_length=20, blank=True)
    # A copy, not a link to a saved address: if the customer moves later, the order still says
    # where it went. Empty for orders collected from the shop.
    delivery_address = models.TextField(
        _("delivery address"),
        blank=True,
        help_text=_("Name, address and phone, as they were when the order was placed. Empty when collected from the shop."),
    )
    # the same address's city and county on their own: the delivery's route goes through them
    delivery_city = models.CharField(_("delivery city"), max_length=60, blank=True)
    delivery_county = models.CharField(_("delivery county"), max_length=60, blank=True)

    # ---- the card payment, on Stripe ----
    # The Checkout Session (cs_...) when paid on Stripe's page, and the payment itself (pi_...):
    # with them, the payment can be looked up on Stripe at any time. Empty for cash.
    stripe_session = models.CharField(_("Stripe session"), max_length=255, blank=True, editable=False)
    stripe_payment = models.CharField(_("Stripe payment"), max_length=255, blank=True, editable=False)
    card = models.CharField(_("card"), max_length=40, blank=True, help_text=_("The card it was paid with, like Visa •••• 4242."))
    receipt_url = models.URLField(_("Stripe's receipt"), max_length=500, blank=True, help_text=_("Stripe's receipt for the payment."))

    # ---- what happened when ----
    confirmed_at = models.DateTimeField(
        _("confirmed at"),
        null=True, blank=True, help_text=_("Paid by card, or placed for cash on delivery: the workshop starts on it.")
    )
    paid_at = models.DateTimeField(_("paid at"), null=True, blank=True)
    delivered_at = models.DateTimeField(_("delivered at"), null=True, blank=True)

    # ---- sending it back ----
    return_reason = models.CharField(_("return reason"), max_length=200, blank=True)
    return_started_at = models.DateTimeField(_("return started at"), null=True, blank=True)
    refund_iban = models.CharField(
        _("IBAN for the refund"), max_length=34, blank=True, help_text=_("Paid in cash: where the money goes back to.")
    )
    refund_id = models.CharField(_("refund id"), max_length=255, blank=True, editable=False, help_text=_("Stripe's refund (re_...)."))
    refund_status = models.CharField(_("refund status"), max_length=20, blank=True, help_text=_("Stripe's: pending, succeeded..."))
    refunded_at = models.DateTimeField(_("refunded at"), null=True, blank=True)

    products = models.ManyToManyField(Instrument, verbose_name=_("instruments"), through="OrderItem", related_name="orders")

    class Meta:
        verbose_name = _("order")
        verbose_name_plural = _("orders")
        ordering = ["-placed_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["placed", "processing", "shipped", "ready", "delivered", "returning", "cancelled", "refunded"]),
                name="order_status_valid",
                violation_error_message=_("The status is placed, processing, shipped, ready, delivered, returning, cancelled or refunded."),
            ),
            models.CheckConstraint(
                # the courier collects the money, so cash on delivery needs a courier
                condition=~Q(payment_method="cash_on_delivery") | Q(by_courier=True),
                name="order_cash_needs_courier",
                violation_error_message=_("Cash on delivery only works with a courier."),
            ),
            models.CheckConstraint(
                # except the one placed straight from the cart, where nothing is asked
                condition=~Q(email="") | Q(payment_method="unspecified"),
                name="order_has_email",
                violation_error_message=_("An order needs an email address, for its updates."),
            ),
            models.CheckConstraint(
                condition=Q(by_courier=False) | ~Q(delivery_address=""),
                name="order_courier_needs_address",
                violation_error_message=_("A courier delivery needs an address."),
            ),
            models.CheckConstraint(
                condition=Q(moneda__in=["ron", "eur"]),
                name="order_currency_valid",
                violation_error_message=_("The currency is lei or euro."),
            ),
        ]

    def __str__(self):
        return ", ".join(str(x) for x in (self.numar, self.user or self.email) if x)

    def save(self, *args, **kwargs):
        if not self.numar:
            self.numar = numar_de_comanda()
            while Order.objects.filter(numar=self.numar).exists():  # taken: 1 chance in 100 million per order
                self.numar = numar_de_comanda()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        """The account's page for its own orders; a guest's order has only its secret link."""
        if self.user_id:
            return reverse("instruments:comanda", args=[self.numar])
        return self.link_secret()

    def link_secret(self):
        """/comanda/<cod>: opens the order without logging in. Sent in its emails."""
        return reverse("instruments:comanda_link", args=[self.cod])

    def total(self):
        """In the order's own currency (moneda)."""
        return sum((i.unit_price * i.quantity for i in self.items.all()), 0)

    def total_scris(self):
        """The total with its currency, for a text: "€903.54", "4.599 lei"."""
        return monede.scrie(self.total(), self.moneda)

    def numar_instrumente(self):
        return sum(i.quantity for i in self.items.all())

    @property
    def asteapta_plata(self):
        """Placed, to be paid by card on Stripe, and not paid yet."""
        return self.status == self.Status.PLACED

    @property
    def fara_detalii(self):
        """Placed straight from the cart, on the site's lab version: there was no checkout to ask where
        it goes and how it's paid. So its page, its journey and its invoice speak in general terms,
        and it can't be sent back (no address to collect it from, nothing paid to give back)."""
        return self.payment_method == self.Payment.UNSPECIFIED

    @property
    def platita_cu_cardul(self):
        return bool(self.stripe_payment or self.stripe_session) and self.paid_at is not None

    @property
    def se_poate_anula(self):
        """Not out of the shop yet: waiting for payment, being prepared, or waiting to be collected.
        A paid one gets its money back."""
        return self.status in (self.Status.PLACED, self.Status.PROCESSING, self.Status.READY)

    @property
    def termen_retur(self):
        """The last moment it can be sent back, or None if it hasn't arrived."""
        if self.delivered_at is None:
            return None
        return self.delivered_at + timedelta(days=settings.RETURN_DAYS)

    @property
    def se_poate_returna(self):
        if self.fara_detalii or self.status != self.Status.DELIVERED or self.termen_retur is None:
            return False
        return timezone.now() <= self.termen_retur

    @property
    def in_desfasurare(self):
        """Something is still to happen on its own: the workshop, the courier, or a return."""
        return self.status in (self.Status.PROCESSING, self.Status.SHIPPED, self.Status.RETURNING)

    def stare_afisata(self):
        """The status as the customer reads it."""
        if self.status == self.Status.DELIVERED and not self.by_courier and not self.fara_detalii:
            return _("Collected")
        return self.get_status_display()

    def motiv_afisat(self):
        """Why it was sent back, in the page's language. It's stored in English, followed by the
        customer's own words if there are any: "It arrived damaged: the neck is cracked"."""
        motiv, doua_puncte, detalii = self.return_reason.partition(": ")
        return f"{gettext(motiv)}{doua_puncte}{detalii}" if motiv else ""

    def adresa_afisata(self):
        """Where it's delivered. The country's line was written in the language the order was placed
        in; here it's in the page's."""
        tara = gettext("Romania")
        return "\n".join(tara if rand in ("Romania", "România") else rand for rand in self.delivery_address.split("\n"))


class TrackingEvent(models.Model):
    """One step of an order's journey, once it has happened: "At the sorting hub, Cluj-Napoca".

    livrare.py writes each step when its time comes. The steps still to come aren't stored: they're
    worked out from the delivery plan whenever the order is shown.
    """

    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="events")
    step = models.CharField(_("step"), max_length=30, help_text=_("The step's key in livrare.py, like hub or delivered."))
    title = models.CharField(_("title"), max_length=120)
    place = models.CharField(_("place"), max_length=120, blank=True)
    happened_at = models.DateTimeField(_("happened at"))

    class Meta:
        verbose_name = _("tracking event")
        verbose_name_plural = _("tracking events")
        ordering = ["happened_at", "id"]
        constraints = [
            # each step once: if two processes reach it at the same moment, the second one fails
            models.UniqueConstraint(fields=["order", "step"], name="trackingevent_step_once"),
        ]

    def __str__(self):
        return f"{self.order.numar}: {self.title}"


class OrderItem(models.Model):
    """One instrument in one order: the link table of the many-to-many, with its own columns."""

    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="items")
    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.PROTECT, related_name="order_items")
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1)
    unit_price = models.DecimalField(
        _("unit price"),
        max_digits=9,
        decimal_places=2,
        help_text=_("The price when the order was placed, in the order's currency. Later price changes don't touch it."),
    )

    class Meta:
        verbose_name = _("order item")
        verbose_name_plural = _("order items")
        constraints = [
            models.UniqueConstraint(
                fields=["order", "instrument"],
                name="orderitem_once_per_order",
                violation_error_message=_("This instrument is already in the order: change its quantity instead."),
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="orderitem_quantity_positive",
                violation_error_message=_("The quantity is at least 1."),
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gt=0), name="orderitem_price_positive",
                violation_error_message=_("The price must be more than 0."),
            ),
        ]

    def __str__(self):
        return f"{self.quantity} × {self.instrument}"

    @property
    def subtotal(self):
        return self.unit_price * self.quantity


class Review(models.Model):
    """A user's stars and words about an instrument. One per user and instrument."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("user"), on_delete=models.CASCADE, related_name="reviews")
    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(_("rating"), help_text=_("From 1 to 5 stars."))
    text = models.TextField(_("text"), max_length=2000, blank=True)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("review")
        verbose_name_plural = _("reviews")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "instrument"],
                name="review_once_per_instrument",
                violation_error_message=_("This user has already reviewed this instrument."),
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="review_rating_1_to_5",
                violation_error_message=_("The rating is from 1 to 5 stars."),
            ),
        ]

    def __str__(self):
        return _("%(nota)s★ for %(instrument)s by %(cont)s") % {"nota": self.rating, "instrument": self.instrument, "cont": self.user}


class Favorite(models.Model):
    """An instrument on a user's wish list."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("user"), on_delete=models.CASCADE, related_name="favorites")
    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="favorited_by")
    added_at = models.DateTimeField(_("added at"), default=timezone.now)
    price_alert = models.BooleanField(_("price alert"), default=False, help_text=_("Email the user when the price drops."))

    class Meta:
        verbose_name = _("favorite")
        verbose_name_plural = _("favorites")
        ordering = ["-added_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "instrument"],
                name="favorite_once_per_instrument",
                violation_error_message=_("This instrument is already on the list."),
            ),
        ]

    def __str__(self):
        return _("%(instrument)s on %(cont)s's list") % {"instrument": self.instrument, "cont": self.user}


class Question(models.Model):
    """A user's question about an instrument, and an employee's answer once there is one."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("user"), on_delete=models.CASCADE, related_name="questions")
    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="questions")
    text = models.TextField(_("text"), max_length=1000)
    asked_at = models.DateTimeField(_("asked at"), default=timezone.now)
    answer = models.TextField(_("answer"), max_length=2000, blank=True)
    answered_by = models.ForeignKey(
        Employee, verbose_name=_("answered by"), on_delete=models.SET_NULL, null=True, blank=True, related_name="answers"
    )
    answered_at = models.DateTimeField(_("answered at"), null=True, blank=True)

    class Meta:
        verbose_name = _("question")
        verbose_name_plural = _("questions")
        ordering = ["-asked_at"]
        constraints = [
            models.CheckConstraint(
                # an answer has a date, and a date has an answer
                condition=(Q(answer="") & Q(answered_at__isnull=True)) | (~Q(answer="") & Q(answered_at__isnull=False)),
                name="question_answer_has_date",
                violation_error_message=_("An answer needs the date it was given, and a date needs an answer."),
            ),
        ]

    def __str__(self):
        return _("%(cont)s about %(instrument)s") % {"cont": self.user, "instrument": self.instrument}


# =====================================================================================
# Lab 7
# =====================================================================================


class Vizualizare(models.Model):
    """An instrument an account looked at, on the instrument's own page (not in a list). Only the
    last settings.VIZUALIZARI_PASTRATE are kept for each account, one row per instrument: looking
    at it again moves it to the front. Promotions go to the accounts that looked at enough
    instruments of a category (views_promotii.py)."""

    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("account"), on_delete=models.CASCADE, related_name="vizualizari")
    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="vizualizari")
    data = models.DateTimeField(_("viewed at"), default=timezone.now)

    class Meta:
        verbose_name = _("product view")
        verbose_name_plural = _("product views")
        ordering = ["-data"]
        constraints = [
            models.UniqueConstraint(fields=["utilizator", "instrument"], name="vizualizare_o_data_pe_instrument"),
        ]

    def __str__(self):
        return _("%(cont)s looked at %(instrument)s") % {"cont": self.utilizator, "instrument": self.instrument}


class Promotie(models.Model):
    """A promotion, emailed when it's made to the accounts that looked at instruments of its
    categories: at least vizualizari_minime of their last settings.VIZUALIZARI_PASTRATE views."""

    nume = models.CharField(_("name"), max_length=100)
    data_creare = models.DateTimeField(_("created"), default=timezone.now)
    data_expirare = models.DateTimeField(_("ends"))
    subiect = models.CharField(_("email subject"), max_length=150)
    mesaj = models.TextField(_("message"), max_length=2000, help_text=_("Goes into every email, under the greeting."))
    # the same three for the accounts whose emails are in Romanian (User.limba); empty: the ones above
    nume_ro = models.CharField(_("name in Romanian"), max_length=100, blank=True, default="")
    subiect_ro = models.CharField(_("email subject in Romanian"), max_length=150, blank=True, default="")
    mesaj_ro = models.TextField(_("message in Romanian"), max_length=2000, blank=True, default="")
    categorii = models.ManyToManyField(Category, related_name="promotii", verbose_name=_("categories"))
    vizualizari_minime = models.PositiveSmallIntegerField(
        _("views needed"), help_text=_("Who gets it: accounts with at least this many recent views in the category.")
    )
    trimise = models.PositiveIntegerField(_("emails sent"), default=0)

    class Meta:
        verbose_name = _("promotion")
        verbose_name_plural = _("promotions")
        ordering = ["-data_creare"]
        # Lab 8: the permission the "50% off" banner gives (views_oferta.py), lost at log out
        permissions = [("vizualizeaza_oferta", "Can see the 50% off offer")]
        constraints = [
            models.CheckConstraint(
                condition=Q(data_expirare__gt=F("data_creare")),
                name="promotie_se_termina_dupa_creare",
                violation_error_message=_("A promotion ends after it's created."),
            ),
            models.CheckConstraint(
                condition=Q(vizualizari_minime__gte=1),
                name="promotie_cel_putin_o_vizualizare",
                violation_error_message=_("At least one view is needed."),
            ),
        ]

    def __str__(self):
        return self.nume

    @property
    def nume_local(self):
        return in_limba_paginii(self, "nume")

    @property
    def subiect_local(self):
        return in_limba_paginii(self, "subiect")

    @property
    def mesaj_local(self):
        return in_limba_paginii(self, "mesaj")


class IncercareLogare(models.Model):
    """A failed login on the site's form: a wrong password, or a username with no account.

    In the database, not in memory, so a server restart doesn't wipe the count (lab 7). Only the
    ones from the last settings.LOGIN_FEREASTRA_MINUTE are kept; older ones are deleted at that
    username's next attempt, and all of them at a successful login (securitate.py)."""

    username = models.CharField(_("username"), max_length=150, db_index=True)
    ip = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    data = models.DateTimeField(_("when"), default=timezone.now, db_index=True)

    class Meta:
        verbose_name = _("failed login")
        verbose_name_plural = _("failed logins")
        ordering = ["-data"]

    def __str__(self):
        return _("%(cont)s from %(ip)s") % {"cont": self.username, "ip": self.ip or _("an unknown address")}


class Accesare(MetodeAccesare, models.Model):
    """One visit to a page of the shop (lab 1's Accesare class, a model since lab 9).

    Recorded by AccesariMiddleware, shown by /log and /accesare<id>. Its methods (the page, the
    parameters, the date as text) are in accesari.MetodeAccesare. Visits older than
    settings.ACCESARI_ARHIVATE_DUPA_ZILE are moved into a zip once a month, as JSON
    (programare.arhiveaza_accesari), and deleted from here."""

    ip_client = models.GenericIPAddressField(_("client's IP"), null=True, blank=True)
    url = models.TextField(_("address"), help_text=_("The full address, with the query string."))
    parametri = models.JSONField(_("parameters"), default=dict, blank=True, help_text=_('The query string\'s values: {"a": ["1", "2"]}.'))
    data = models.DateTimeField(_("when"), default=timezone.now, db_index=True)
    # who was logged in, if anyone: the line between this table and the users in the second
    # diagram. SET_NULL: deleting an account keeps its visits, without the name
    utilizator = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=_("account"), on_delete=models.SET_NULL, null=True, blank=True, related_name="accesari",
    )
    # lab 11, task 3: every SQL command the page needed, in order: [{"sql": "SELECT ...", "durata": 0.42}],
    # the time in milliseconds. Written by AccesariMiddleware once the page is ready.
    sql = models.JSONField(_("SQL commands"), default=list, blank=True)

    class Meta:
        verbose_name = _("visit")
        verbose_name_plural = _("visits")
        ordering = ["id"]


class Nota(models.Model):
    """Lab 11, task 2: the rating (1 to 5) an account gave an instrument it bought, from the link
    in the monthly email (note.py). One per account and instrument, however many times it was
    bought; once it's given, the emails about that instrument stop."""

    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("account"), on_delete=models.CASCADE, related_name="note")
    instrument = models.ForeignKey(Instrument, verbose_name=_("instrument"), on_delete=models.CASCADE, related_name="note")
    valoare = models.PositiveSmallIntegerField(_("rating"), help_text=_("1 to 5 stars."))
    data = models.DateTimeField(_("given on"), default=timezone.now)

    class Meta:
        verbose_name = _("rating")
        verbose_name_plural = _("ratings")
        ordering = ["-data"]
        constraints = [
            models.UniqueConstraint(
                fields=["utilizator", "instrument"],
                name="nota_o_data_pe_instrument",
                violation_error_message=_("This account has already rated this instrument."),
            ),
            models.CheckConstraint(
                condition=Q(valoare__gte=1, valoare__lte=5),
                name="nota_intre_1_si_5",
                violation_error_message=_("A rating is 1 to 5 stars."),
            ),
        ]

    def __str__(self):
        return _("%(cont)s gave %(instrument)s %(nota)s/5") % {
            "cont": self.utilizator, "instrument": self.instrument, "nota": self.valoare,
        }
