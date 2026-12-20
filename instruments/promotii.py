"""Lab 7, task 2: product views, and promotions emailed to the accounts that looked at a category.

1. An account opens an instrument's own page: the view is saved (Vizualizare). Each account keeps
   only its last settings.VIZUALIZARI_PASTRATE (N), one per instrument: looking at one again moves
   it to the front, and saving the (N+1)th deletes the oldest.
2. Staff make a promotion on /promotii (views_promotii.py) for some categories. Who gets it: in
   each category, the accounts with at least K of their kept views there (K < N, the form's
   "views needed", settings.PROMOTII_VIZUALIZARI_MINIME by default), whose email is confirmed and
   who didn't turn the offers off.
3. Every email is plain text (send_mass_mail can't send HTML), from the category's own template in
   templates/instruments/emailuri/promotii/: <category's name as a slug>.txt. Only categories with
   a template can have promotions. Each email is made for its reader: their name, the instruments
   of that category they looked at, and a link to stop these emails.
   In Romanian for the accounts whose language it is (User.limba), with the promotion's Romanian
   name, subject and message if the staff wrote them (the form has a box for each).
4. All the emails of the promotion, every category's, go out in one send_mass_mail() call, over
   one connection to the mail server. One email per person and category: a message with several
   people in "To" would show each of them the others' addresses.
"""
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.mail import send_mass_mail
from django.db import transaction
from django.db.models import Count, Q
from django.template import TemplateDoesNotExist
from django.template.loader import get_template
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.text import slugify

from .emailuri import adresa_completa, in_limba_lui
from .models import Category, Vizualizare

jurnal = logging.getLogger(__name__)

SARE_DEZABONARE = "resonance.oferte.dezabonare"


# ---------- 1. views ----------


def inregistreaza_vizualizare(utilizator, instrument):
    """Saves that this account looked at this instrument now, and keeps only its last N."""
    with transaction.atomic():
        Vizualizare.objects.update_or_create(utilizator=utilizator, instrument=instrument, defaults={"data": timezone.now()})
        # the (N+1)th and older: the lab says delete the oldest when there are more than N
        prea_vechi = list(
            Vizualizare.objects.filter(utilizator=utilizator).order_by("-data", "-pk")
            .values_list("pk", flat=True)[settings.VIZUALIZARI_PASTRATE:]
        )
        sterse = Vizualizare.objects.filter(pk__in=prea_vechi).delete()[0] if prea_vechi else 0
    # DEBUG (lab 7, task 4): only useful while following what the site does, step by step
    jurnal.debug("Saved a view of %r by %s%s.", instrument.name, utilizator.username,
                 f"; deleted {sterse} older one{'s' if sterse > 1 else ''}" if sterse else "")


# ---------- 2. who gets it ----------


def sablon(categorie):
    """The category's email template, or None if it has none: promotii/electric-guitars.txt"""
    try:
        return get_template(f"instruments/emailuri/promotii/{slugify(categorie.name)}.txt")
    except TemplateDoesNotExist:
        return None


def categorii_cu_sablon():
    """The categories a promotion can be for: the ones with a template."""
    return Category.objects.filter(pk__in=[c.pk for c in Category.objects.all() if sablon(c) is not None])


def destinatari(categorie, minim):
    """The accounts with at least `minim` kept views of this category's instruments, that can get
    it: active, email confirmed, not blocked, offers not turned off."""
    return (
        get_user_model().objects.filter(is_active=True, email_confirmat=True, blocat=False, primeste_oferte=True)
        .annotate(vazute=Count("vizualizari", filter=Q(vizualizari__instrument__category=categorie)))
        .filter(vazute__gte=minim)
        .order_by("username")
    )


# ---------- 3. the emails ----------


def link_dezabonare(utilizator):
    """A link that turns the offers off without logging in. Signed with SECRET_KEY: nobody can make
    one for someone else's account."""
    return adresa_completa(reverse("instruments:dezabonare", args=[signing.dumps(utilizator.pk, salt=SARE_DEZABONARE)]))


def cont_din_dezabonare(token):
    try:
        return get_user_model().objects.filter(pk=signing.loads(token, salt=SARE_DEZABONARE)).first()
    except signing.BadSignature:
        return None


@in_limba_lui
def mesaj(utilizator, promotie, categorie, sablon_categorie):
    """One account's email, (subject, text), in its language: the template's variables are the
    subject, the end date, and the rest."""
    vazute = (
        Vizualizare.objects.filter(utilizator=utilizator, instrument__category=categorie)
        .select_related("instrument").order_by("-data")
    )
    return promotie.subiect_local, sablon_categorie.render({
        "subiect": promotie.subiect_local,
        "data_expirare": date_format(timezone.localtime(promotie.data_expirare), "l j F Y, H:i"),
        "nume_promotie": promotie.nume_local,
        "mesaj": promotie.mesaj_local,
        "categorie": categorie,
        "nume_client": utilizator.first_name or utilizator.username,
        "instrumente": [v.instrument.name for v in vazute],
        "link": adresa_completa(categorie.get_absolute_url()),
        "link_dezabonare": link_dezabonare(utilizator),
        "companie": settings.COMPANY_INFO,
    })


def trimite(promotie):
    """Emails the promotion: groups the accounts by category, makes each one's email from its
    category's template, and sends them all with a single send_mass_mail(). Returns how many went
    to each category ({category: number}) and saves the total on the promotion."""
    pe_categorii = {}
    emailuri = []
    for categorie in promotie.categorii.order_by("display_order", "name"):
        sablon_categorie = sablon(categorie)
        if sablon_categorie is None:
            continue
        conturi = list(destinatari(categorie, promotie.vizualizari_minime))
        pe_categorii[categorie] = len(conturi)
        emailuri += [
            (*mesaj(u, promotie, categorie, sablon_categorie), None, [u.email])  # None: DEFAULT_FROM_EMAIL
            for u in conturi
        ]
    trimise = send_mass_mail(emailuri) if emailuri else 0  # one call, one connection, every email
    promotie.trimise = trimise
    promotie.save(update_fields=["trimise"])
    # INFO (lab 7, task 4): what went out, for the record
    jurnal.info("Promotion %r emailed %d times: %s.", promotie.nume, trimise,
                ", ".join(f"{c.name} {n}" for c, n in pe_categorii.items()) or "no category")
    return pe_categorii
