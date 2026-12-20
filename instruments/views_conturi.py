"""Lab 6: signing up, logging in and out, the profile page, and changing the details or password.

Django's auth app does the hard parts: login() remembers the user in the session, logout()
forgets everything in it, and the password forms check and hash passwords. These views put the
site's forms and pages around them.
"""
import logging
import uuid
from datetime import date

import stripe
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetDoneView, PasswordResetView
from django.core.exceptions import NON_FIELD_ERRORS
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import dateformat, timezone
from django.utils.html import format_html, format_html_join
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from . import emailuri, plati, securitate
from .cache_site import pagina_profil
from .comenzi import leaga_de_cont
from .forms import (
    AdresaForm,
    DateContForm,
    InregistrareForm,
    LoginForm,
    ParolaForm,
    ParolaNouaForm,
    ParolaUitataForm,
    email_ascuns,
)
from .models import Address, Category, Order, Profile, User
from .validatori import e_romania

jurnal = logging.getLogger(__name__)

# The key of the user's details in the session
CHEIE_SESIUNE = "cont"
# The account whose confirmation email this browser may ask for again (lab 7): set at sign-up, and
# at a login with the right password but the email not confirmed yet
CHEIE_DE_CONFIRMAT = "de_confirmat"


# Changes when what's kept in the session changes: a copy with another one, saved before the site
# was updated, is made again (profil)
VERSIUNE_SESIUNE = 2


def date_sesiune(utilizator):
    """The user's details, for the profile page, ready to be kept in the session.

    The session is stored as JSON (in the django_session table), so only text, numbers, lists and
    dicts: the dates are text here ("2026-12-16"), and the profile is None when there isn't one.
    They're kept the way the tables have them, not the way the page shows them: the page can change
    its language while the session lives (date_afisate).
    """
    # Read from the table, not from utilizator.profile: Django keeps the profile it loaded once on
    # the user object, so right after saving the form that copy could be the old one.
    profil = Profile.objects.filter(user=utilizator).select_related("favorite_category").first()  # None: no row
    categorie = profil and profil.favorite_category
    adresa = utilizator.addresses.first()  # the default one comes first
    return {
        "versiune": VERSIUNE_SESIUNE,
        "id": utilizator.pk,
        "utilizator": {
            "username": utilizator.username,
            "first_name": utilizator.first_name,
            "last_name": utilizator.last_name,
            "email": utilizator.email,
            "phone": utilizator.phone,
            "street": utilizator.street,
            "city": utilizator.city,
            "county": utilizator.county,
            "country": utilizator.country,
            "date_joined": timezone.localtime(utilizator.date_joined).date().isoformat(),
        },
        "profil": profil
        and {
            "date_of_birth": profil.date_of_birth.isoformat() if profil.date_of_birth else "",
            "level": profil.level,
            "favorite_category": {"name": categorie.name, "name_ro": categorie.name_ro} if categorie else None,
        },
        "adresa": adresa and {camp: getattr(adresa, camp) for camp in ("full_name", "street", "city", "county", "phone")},
        "salvat_la": timezone.localtime().strftime("%H:%M"),
    }


def _data(text):
    """2026-12-16, as the session keeps a date → 16 December 2026, in the page's language."""
    return dateformat.format(date.fromisoformat(text), "j F Y") if text else ""


def date_afisate(cont):
    """The session's copy, as the profile page shows it: the dates, the level, the category and the
    address's country in the page's language. Nothing is read from the database for it."""
    profil = cont["profil"]
    if profil:
        categorie = profil["favorite_category"]
        profil = {
            "date_of_birth": _data(profil["date_of_birth"]),
            "level": dict(Profile.Level.choices).get(profil["level"], ""),
            "favorite_category": Category(**categorie).nume_local if categorie else "",
        }
    return {
        **cont,
        "utilizator": {**cont["utilizator"], "date_joined": _data(cont["utilizator"]["date_joined"])},
        "profil": profil,
        "adresa": Address(**cont["adresa"]).text() if cont["adresa"] else "",
    }


def _salveaza_in_sesiune(request, utilizator):
    request.session[CHEIE_SESIUNE] = date_sesiune(utilizator)
    return request.session[CHEIE_SESIUNE]


def inregistrare(request):
    if request.user.is_authenticated:
        return redirect("instruments:profil")
    # ?comanda=<code>: from a guest order's email ("create an account and this order joins it")
    cod = request.POST.get("comanda") or request.GET.get("comanda", "")
    if request.method == "POST":
        form = InregistrareForm(request.POST)
        if form.is_valid():
            utilizator = form.save()  # the user's row (waiting for its email to be confirmed), and the profile's if filled in
            _prima_adresa(utilizator)
            # INFO (lab 7, task 4): a new account
            jurnal.info("New account %s (%s), waiting for its email to be confirmed.", utilizator.username, utilizator.email)
            trimis = emailuri.confirmare_email(utilizator)  # lab 7: the welcome email, with the link
            request.session[CHEIE_DE_CONFIRMAT] = utilizator.pk  # the next page can send it again
            if cod and (numar := leaga_de_cont(utilizator, cod)):
                messages.success(request, ngettext(
                    "Your order is in your account already.", "Your %(numar)s orders are in your account already.", numar,
                ) % {"numar": numar})
            if not trimis:
                messages.error(request, _("The welcome email couldn't be sent just now. Try again with the button below in a minute."))
            return redirect("instruments:inregistrare_trimis")
        if form.has_error("username", "admin"):
            # lab 7: someone tried to sign up as "admin". Refused by the form; the admins are told.
            securitate.inregistrare_admin(request, form.data.get("email", "").strip())
        messages.error(request, _("The account wasn't created. The notes next to the fields say what to change."))
    else:
        comanda = Order.objects.filter(cod=cod, user__isnull=True).first() if _e_cod(cod) else None
        form = InregistrareForm(initial={"email": comanda.email} if comanda else None)
    return render(request, "instruments/inregistrare.html", {"form": form, "cod_comanda": cod if _e_cod(cod) else ""})


def _de_confirmat(request):
    """The account this browser just made, or tried to log in to, while its email isn't confirmed."""
    pk = request.session.get(CHEIE_DE_CONFIRMAT)
    return User.objects.filter(pk=pk, email_confirmat=False).first() if pk else None


def inregistrare_trimis(request):
    """After sign-up: "check your email", with a button to send the link again."""
    utilizator = _de_confirmat(request)
    if utilizator is None:
        return redirect("instruments:login")
    return render(request, "instruments/inregistrare_trimis.html", {
        "utilizator": utilizator, "email": utilizator.email, "ore": settings.CONFIRMARE_EMAIL_ORE,
    })


def confirma_mail(request, cod):
    """/confirma_mail/<cod>: the link of the welcome email (lab 7). The page says what happened:
    confirmed now, confirmed already (the link opened again), the link too old, or no such link."""
    utilizator = User.objects.filter(cod=cod).first()
    if utilizator is None:
        stare = "necunoscut"
    elif utilizator.email_confirmat:
        stare = "deja"
    elif utilizator.cod_expirat:
        stare = "expirat"
    else:
        utilizator.email_confirmat = True
        utilizator.save(update_fields=["email_confirmat"])
        stare = "confirmat"
        # INFO (lab 7, task 4): the account can be used now
        jurnal.info("Account %s confirmed its email.", utilizator.username)
        # Opened in the browser that signed up a moment ago (it knew the password): logged in, so
        # "Go to your profile" goes straight there. From anywhere else, the profile asks to log in.
        if request.session.get(CHEIE_DE_CONFIRMAT) == utilizator.pk and not request.user.is_authenticated and not utilizator.blocat:
            login(request, utilizator, backend="django.contrib.auth.backends.ModelBackend")
            request.session.set_expiry(0)
            _salveaza_in_sesiune(request, utilizator)
    return render(request, "instruments/confirma_mail.html", {
        "stare": stare, "utilizator": utilizator, "cod": cod, "ore": settings.CONFIRMARE_EMAIL_ORE,
        "zile_retur": settings.RETURN_DAYS,
    }, status=404 if stare == "necunoscut" else 200)


@require_POST
def retrimite_confirmarea(request):
    """Sends the welcome email again: for the account this browser signed up or logged in with, or
    for the code of a link that ran out (its page has the button). A code that ran out is replaced;
    one still valid is sent again as it is."""
    cod = request.POST.get("cod", "")
    utilizator = User.objects.filter(cod=cod, email_confirmat=False).first() if cod else _de_confirmat(request)
    if utilizator is None:
        messages.info(request, _("That account's email is confirmed already, or the link is unknown. Log in."))
        return redirect("instruments:login")
    if utilizator.cod_expirat:
        utilizator.cod_nou()
        utilizator.save(update_fields=["cod", "cod_generat_la"])
    if emailuri.confirmare_email(utilizator):
        messages.success(request, _("We've sent the link again, to %(email)s. It can take a minute; check the spam folder too.") % {
            "email": email_ascuns(utilizator.email),
        })
    else:
        messages.error(request, _("The email couldn't be sent just now. Try again in a minute."))
    request.session[CHEIE_DE_CONFIRMAT] = utilizator.pk
    return redirect("instruments:inregistrare_trimis")


def _e_cod(text):
    try:
        uuid.UUID(str(text))
        return True
    except ValueError:
        return False


def _prima_adresa(utilizator):
    """The address typed at sign-up becomes the account's first saved address, for checkout."""
    if utilizator.street and utilizator.city and e_romania(utilizator.country):
        Address.objects.create(
            user=utilizator,
            label=_("Home"),
            full_name=utilizator.get_full_name() or utilizator.username,
            phone=utilizator.phone,
            street=utilizator.street,
            city=utilizator.city,
            county=utilizator.county,
            is_default=True,
        )


def autentificare(request):
    if request.user.is_authenticated:
        return redirect("instruments:profil")
    # where to go after logging in: a page that asked for it (?next=/profil), or the profile
    urmatoarea = request.POST.get("next") or request.GET.get("next", "")
    context = {"next": urmatoarea}
    if request.method == "POST":
        username = request.POST.get("username", "")
        # Lab 7: a suspended account isn't even checked: its password is what's being guessed
        suspendat = securitate.cont_suspendat(username)
        if suspendat is not None:
            form = LoginForm(request, initial={"username": username})
            context.update(form=form, suspendat=suspendat)
            return render(request, "instruments/login.html", context)

        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            utilizator = form.get_user()
            securitate.logare_reusita(utilizator.username)  # the failed attempts before don't count any more
            prima_data = utilizator.last_login is None  # login() is about to fill it in
            login(request, utilizator)  # puts the user's id in the session, under a new session key
            if form.cleaned_data["pastreaza"]:
                # the session cookie lasts a day, even after the browser is closed
                request.session.set_expiry(settings.SESIUNE_PASTRATA)
            else:
                # 0: a cookie without an end date, which the browser deletes when it closes
                request.session.set_expiry(0)
            _salveaza_in_sesiune(request, utilizator)
            salut = _("Welcome, %(nume)s.") if prima_data else _("Welcome back, %(nume)s.")
            messages.success(request, salut % {"nume": utilizator.first_name or utilizator.username})
            # only an address of this site: ?next=https://elsewhere.example would send people away
            if url_has_allowed_host_and_scheme(urmatoarea, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(urmatoarea)
            return redirect("instruments:profil")

        if form.has_error(NON_FIELD_ERRORS, "invalid_login"):
            # Lab 7: counted; this one may set off the alerts, or suspend the account
            context["suspendat"] = securitate.logare_esuata(request, username)
            if not context["suspendat"]:
                messages.error(request, _("You aren't logged in. Check the username and password."))
        elif form.has_error(NON_FIELD_ERRORS, "neconfirmat"):
            # the right password, the email not confirmed: the page offers to send the link again
            request.session[CHEIE_DE_CONFIRMAT] = form.get_user().pk
            context["de_confirmat"] = form.get_user()
    else:
        form = LoginForm(request, initial={"username": request.GET.get("username", "")})
    context["form"] = form
    return render(request, "instruments/login.html", context)


def cere_deblocare(request, token=None):
    """Lab 7: the unlock email, asked for by the button next to the login form (POST, with the
    username) or by the "cere deblocare" link in the suspension email (GET, with a signed token)."""
    if token is not None:
        utilizator = securitate.cont_din_token(token)
    elif request.method == "POST":
        utilizator = securitate.cont_suspendat(request.POST.get("username", ""))
    else:
        return redirect("instruments:login")
    rezultat = securitate.trimite_deblocare(utilizator) if utilizator is not None else None
    if rezultat == "trimis":
        messages.success(request, _("We've emailed a link that unlocks the account to %(email)s. Open it, then log in.") % {
            "email": email_ascuns(utilizator.email),
        })
    elif rezultat == "recent":
        messages.info(request, _("The unlock email went out less than a minute ago. Check your inbox, and the spam folder."))
    else:
        messages.info(request, _("That account isn't suspended any more. Log in."))
    username = utilizator.username if utilizator is not None else request.POST.get("username", "")
    return redirect(f"{reverse('instruments:login')}?{urlencode({'username': username})}" if username else "instruments:login")


def deblocare(request, cod):
    """Lab 7: the one-time link of the unlock email."""
    utilizator = securitate.deblocheaza(cod)
    if utilizator is None:
        messages.info(request, _("This unlock link was used already, or the account unlocked by itself. Log in."))
        return redirect("instruments:login")
    messages.success(request, _("Your account is unlocked. Log in."))
    return redirect(f"{reverse('instruments:login')}?{urlencode({'username': utilizator.username})}")


@require_POST  # only a form's button logs out: a link could be followed by a prefetching browser
def iesire(request):
    logout(request)  # deletes the session: the user's id and the details kept in it
    messages.info(request, _("You're logged out."))
    return redirect("instruments:index")


@pagina_profil  # lab 11, task 1: the whole page in the cache, for 5 days or until the account changes
@login_required
def profil(request):
    date_ = request.session.get(CHEIE_SESIUNE)
    if not date_ or date_.get("id") != request.user.pk or date_.get("versiune") != VERSIUNE_SESIUNE:
        # logged in some other way (through the admin): the session doesn't have them yet; or it
        # has them the way an older version of the site kept them
        date_ = _salveaza_in_sesiune(request, request.user)
    return render(
        request,
        "instruments/profil.html",
        {
            "cont": date_afisate(date_),
            "pana_la_inchidere": request.session.get_expire_at_browser_close(),
            "expira": timezone.localtime(request.session.get_expiry_date()),
        },
    )


# ---------- "Your details": the account, its saved addresses and its saved cards ----------
# One page for everything the account keeps: the form with the account and the profile (lab 6),
# then the saved addresses and the saved cards, each with its own small forms (views_portofel.py).


def _urmatoarea(request):
    """?next=: the page whose pencil sent the user here (a box filled in from the account, on the
    contact page or at checkout). Saving or cancelling goes back there; only an address on this site."""
    adresa = request.POST.get("next") or request.GET.get("next", "")
    if url_has_allowed_host_and_scheme(adresa, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return adresa
    return ""


def spre_detalii(request, sectiune="", **parametri):
    """The address of "Your details", at one of its parts (#adrese, #carduri), keeping ?next=."""
    urmatoarea = _urmatoarea(request)
    if urmatoarea:
        parametri["next"] = urmatoarea
    return (reverse("instruments:date_cont") + ("?" + urlencode(parametri) if parametri else "")
            + ("#" + sectiune if sectiune else ""))


# What "Your details" opens with, the next time it's drawn, kept in the session so the address in
# the browser stays /profil/date (like the tags' window on /produse, which isn't in the address):
#   CHEIE_PANOU: "adrese" or "carduri", that part's window, open at its list, after an action sent from it
#   CHEIE_ADRESA: an address's form that came back with mistakes, {"id", "date", "din_lista"}
CHEIE_PANOU = "detalii_panou"
CHEIE_ADRESA = "detalii_adresa"


def din_panou(request, parte):
    """True when the action came from that part's window ("See all": "adrese" or "carduri"). The
    window's forms send toate=<parte>; Stripe brings it back in the address it returns to."""
    return parte in (request.POST.get("toate"), request.GET.get("toate"))


def inapoi_la(request, parte):
    """Where an address's or card's action goes back to: "Your details" at that part (#adrese), or,
    sent from its window, "Your details" with the window open again at its list (no #: jumping
    there would take the keyboard out of the window)."""
    if din_panou(request, parte):
        request.session[CHEIE_PANOU] = parte
        return spre_detalii(request)
    return spre_detalii(request, parte)


def _fereastra_adresei(form, adresa):
    """What the template needs for one address's form, a view of the addresses' window
    (adresa.html): None for a new address. Its id names the view."""
    return {"form": form, "adresa": adresa, "id": f"adresa-{adresa.pk}" if adresa else "adresa-noua"}


# How many saved addresses and cards "Your details" shows. The others are in each part's window,
# behind "See all".
ARATATE_ADRESE = 2
ARATATE_CARDURI = 3


def pagina_detalii(request, form=None):
    """Draws "Your details". form: the account's form, sent with errors (otherwise a fresh one).
    An address's form that came back with mistakes (CHEIE_ADRESA) opens the window at it, showing them."""
    utilizator = request.user
    urmatoarea = _urmatoarea(request)
    # the window to open at its list, after an action sent from it (read once)
    toate = request.session.pop(CHEIE_PANOU, "")
    # ?adresa=noua or ?adresa=<id>: the addresses' window starts open at that form (the old address
    # of each form, /profil/adrese/<id>, opened as a page, comes here)
    deschisa = request.GET.get("adresa", "")
    din_lista = False
    form_adresa = None
    de_corectat = request.session.pop(CHEIE_ADRESA, None)
    if de_corectat:
        existenta = utilizator.addresses.filter(pk=de_corectat["id"]).first() if de_corectat["id"] != "noua" else None
        if existenta or de_corectat["id"] == "noua":
            prefix = f"adresa-{existenta.pk}" if existenta else "adresa-noua"
            form_adresa = AdresaForm(de_corectat["date"], instance=existenta, prefix=prefix)
            form_adresa.is_valid()  # finds the mistakes again, to show them
            deschisa, din_lista = str(de_corectat["id"]), de_corectat["din_lista"]

    ferestre = []
    for adresa in utilizator.addresses.all():
        f = form_adresa if form_adresa is not None and form_adresa.instance.pk == adresa.pk else None
        # a prefix for each one, so the forms' fields don't share ids (id_adresa-3-street)
        f = f or AdresaForm(instance=adresa, prefix=f"adresa-{adresa.pk}")
        ferestre.append(_fereastra_adresei(f, adresa))
    noua = form_adresa if form_adresa is not None and not form_adresa.instance.pk else AdresaForm(prefix="adresa-noua")

    # the view the addresses' window opens at: a form that exists (not someone else's address), or the list
    vedere = f"adresa-{deschisa}" if deschisa else ""
    if vedere not in {d["id"] for d in ferestre} | {"adresa-noua"}:
        vedere = "adrese-toate" if toate == "adrese" else ""
    panou_adrese = {"vedere": vedere, "din_lista": din_lista and vedere != "adrese-toate"}

    carduri, eroare_carduri = [], False
    if plati.configurat():
        try:
            carduri = plati.carduri(utilizator)  # Stripe keeps them; it's asked each time
        except stripe.StripeError:
            eroare_carduri = True
    panou_carduri = {"vedere": "carduri-toate" if toate == "carduri" and plati.configurat() and not eroare_carduri else ""}

    # Each message shows where its action was: the address's or card's under that part's title (in
    # its window, when the window opens at its list), the others at the top. Reading them here marks
    # them as shown, like looping over them does.
    mesaje = {"adrese": [], "carduri": [], "": []}
    for mesaj in messages.get_messages(request):
        mesaje[mesaj.extra_tags if mesaj.extra_tags in mesaje else ""].append(mesaj)
    in_panou_adrese = panou_adrese["vedere"] == "adrese-toate"
    in_panou_carduri = bool(panou_carduri["vedere"])

    return render(request, "instruments/date_cont.html", {
        "form": form or DateContForm(instance=utilizator),
        "next": urmatoarea,
        "cu_next": urlencode({"next": urmatoarea}) if urmatoarea else "",
        "adrese": ferestre,
        "adrese_pe_pagina": ferestre[:ARATATE_ADRESE],
        "mai_multe_adrese": len(ferestre) > ARATATE_ADRESE,
        "adresa_noua": _fereastra_adresei(noua, None),
        "panou_adrese": panou_adrese,
        "carduri": carduri,
        "carduri_pe_pagina": carduri[:ARATATE_CARDURI],
        "mai_multe_carduri": len(carduri) > ARATATE_CARDURI,
        "panou_carduri": panou_carduri,
        "eroare_carduri": eroare_carduri,
        "plata_card": plati.configurat(),
        "sandbox": plati.in_sandbox(),
        # Stripe's card form in the cards' window, instead of Stripe's page (settings.STRIPE_PUBLISHABLE_KEY)
        "card_in_pagina": plati.cheie_publica(),
        "stripe_js": plati.STRIPE_JS,
        "mesaje_sus": mesaje[""],
        "mesaje_adrese": [] if in_panou_adrese else mesaje["adrese"],
        "mesaje_panou_adrese": mesaje["adrese"] if in_panou_adrese else [],
        "mesaje_carduri": [] if in_panou_carduri else mesaje["carduri"],
        "mesaje_panou_carduri": mesaje["carduri"] if in_panou_carduri else [],
    })


def campuri_goale(utilizator):
    """Lab 9, task 5: the optional details this account left empty, by their labels on the form:
    the fields of "Your details" that aren't required (the checkboxes aside: unticked is an
    answer), and the delivery address (the saved ones are this page's addresses)."""
    form = DateContForm(instance=utilizator)
    goale = [
        str(camp.label) for nume, camp in form.fields.items()
        if not camp.required and not isinstance(camp, forms.BooleanField) and form.initial.get(nume) in (None, "", [])
    ]
    if not utilizator.addresses.exists():
        goale.append(_("Delivery address"))
    return goale


@login_required
def date_cont(request):
    """/profil/date, "Actualizează date" on the profile page (lab 9, task 5): the account's form,
    filled in with what's saved, and its saved addresses and cards."""
    if request.method == "POST":
        form = DateContForm(request.POST, instance=request.user)
        if not form.has_changed():
            # lab 9, task 5: sent as it was; nothing to save
            messages.info(request, _("Nothing changed: your details are the same as before, so there was nothing to save."))
            return redirect(spre_detalii(request))
        if form.is_valid():
            utilizator = form.save()  # and the profile: added, updated, or removed if emptied
            _salveaza_in_sesiune(request, utilizator)  # the page shows the session's copy
            messages.success(request, _("Your details are saved."))
            return redirect(_urmatoarea(request) or "instruments:profil")
        messages.error(request, _("Nothing was saved. The notes next to the fields say what to change."))
        return pagina_detalii(request, form)
    if "card" in request.GET:
        # back from Stripe's page for adding a card (views_portofel.card_nou): a message if it was
        # saved, then the same page without ?card=, at the cards, so reloading doesn't repeat it
        if request.GET["card"] == "salvat":
            messages.success(request, _("Your card is saved. It's offered first at checkout."), extra_tags="carduri")
        return redirect(inapoi_la(request, "carduri"))
    goale = campuri_goale(request.user)
    if goale:
        # lab 9, task 5: one message, in red (an error's look), with every empty field in one list
        messages.error(request, format_html(
            "{}<ul>{}</ul>",
            _("You left some details empty. Fill them in below, so we can help you better:"),
            format_html_join("", "<li>{}</li>", ((g,) for g in goale)),
        ), extra_tags="date-lipsa")
    return pagina_detalii(request)


@login_required
def parola(request):
    # An account made with Google has no password yet: it sets one, without a "current password".
    parola_noua = not request.user.has_usable_password()
    Formular = ParolaNouaForm if parola_noua else ParolaForm
    if request.method == "POST":
        form = Formular(request.user, request.POST)
        if form.is_valid():
            utilizator = form.save()
            # A new password logs the user out everywhere, this browser included, unless the
            # session is told about it: then only the other browsers are logged out.
            update_session_auth_hash(request, utilizator)
            messages.success(request, _("Your password is changed. Any other browser you were logged in on is now logged out."))
            return redirect("instruments:profil")
        messages.error(request, _("The password wasn't changed. The notes next to the fields say why."))
    else:
        form = Formular(request.user)
    return render(request, "instruments/parola.html", {"form": form, "parola_noua": parola_noua})


# ---------- "Forgot your password?" ----------
# Django's own views do the work: PasswordResetView emails a link with a token made from the
# account's current password and last login, so it stops working once it's used (the password
# changes) or after settings.PASSWORD_RESET_TIMEOUT. PasswordResetConfirmView checks the token
# and shows the form for the new password. These give them the site's forms, pages and emails.

class ParolaUitata(PasswordResetView):
    def get_form_kwargs(self):
        # logged in: the account's email is filled in and locked (forms.din_cont)
        return {**super().get_form_kwargs(), "utilizator": self.request.user}


parola_uitata = ParolaUitata.as_view(
    form_class=ParolaUitataForm,
    template_name="instruments/parola_uitata.html",
    email_template_name="instruments/email_parola_uitata.txt",
    html_email_template_name="instruments/emailuri/parola_uitata.html",
    subject_template_name="instruments/subiect_parola_uitata.txt",
    # the emails are made without a request, so without the context processors: {{ companie }} by hand
    extra_email_context={"companie": settings.COMPANY_INFO, "site": settings.SITE_URL},
    success_url=reverse_lazy("instruments:parola_uitata_trimis"),
)

# the same page whether an account has that address or not: see ParolaUitataForm
parola_uitata_trimis = PasswordResetDoneView.as_view(template_name="instruments/parola_uitata_trimis.html")


class ParolaNoua(PasswordResetConfirmView):
    """The link from the email. Django first moves the token into the session and redirects to an
    address with "set-password" in its place, so the token doesn't stay in the browser's history
    or leak to other sites in the Referer header."""

    form_class = ParolaNouaForm
    template_name = "instruments/parola_noua.html"

    def form_valid(self, form):
        raspuns = super().form_valid(form)  # saves the password; the old sessions stop working
        if not self.user.email_confirmat:
            # the link came to the account's email, so opening it proves the address too (lab 7)
            User.objects.filter(pk=self.user.pk).update(email_confirmat=True)
        messages.success(self.request, _("Your password is changed. Log in with it."))
        return raspuns

    def get_success_url(self):
        # the login form, with the username already typed in
        return f"{reverse('instruments:login')}?{urlencode({'username': self.user.username})}"


parola_noua = ParolaNoua.as_view()
