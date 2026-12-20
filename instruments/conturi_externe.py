"""What "Sign in with Google" and "Sign in with GitHub" share.

Both are OAuth 2.0's "authorization code" flow, with PKCE:

1. The button sends its form to the provider's start view, which calls porneste(): a random
   "state" and a PKCE secret are saved in the session, and the browser goes to the provider.
2. The person says yes on the provider's site. Their password there never reaches us.
3. The provider sends the browser back with a one-time code. flux_intors() checks that the answer
   carries this session's state. Then the provider's own view trades the code (server to server,
   with the client secret and the PKCE secret) for who the person is.
4. conecteaza() finds, links or creates the account, and logs the person in like the login form.

Each provider's part: views_google.py and views_github.py. Setup: docs/google.md, docs/github.md.
"""
import base64
import hashlib
import re
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from .forms import NUME_REZERVATE
from .views_conturi import _salveaza_in_sesiune

# The providers, in the order their buttons appear. Each one has, in settings (from .env),
# <NAME>_CLIENT_ID and <NAME>_CLIENT_SECRET, and two URLs: "<name>" and "<name>_inapoi".
FURNIZORI = ("google", "github")


def configurat(furnizor):
    """True when .env has the provider's client id and secret; until then its button stays hidden."""
    prefix = furnizor.upper()
    return bool(getattr(settings, f"{prefix}_CLIENT_ID", "") and getattr(settings, f"{prefix}_CLIENT_SECRET", ""))


def furnizori_activi():
    return [furnizor for furnizor in FURNIZORI if configurat(furnizor)]


def adresa_inapoi(request, furnizor):
    """Where the provider sends the browser back. Must be exactly one of the addresses set for
    the client on the provider's site."""
    return request.build_absolute_uri(reverse(f"instruments:{furnizor}_inapoi"))


def porneste(request, furnizor):
    """Saves the flow's data in the session. Returns the state and the PKCE challenge to send."""
    # state: a random value the provider sends back unchanged. If the answer doesn't carry the one
    # in this session, it wasn't started by this person on this site, and it's refused.
    state = secrets.token_urlsafe(32)
    # PKCE: a random secret, of which the provider gets only the SHA-256 hash now. The code it
    # sends back is useless without the secret itself, which never leaves the server.
    verificator = secrets.token_urlsafe(64)
    provocare = base64.urlsafe_b64encode(hashlib.sha256(verificator.encode()).digest()).rstrip(b"=").decode()
    urmatoarea = request.POST.get("next", "")
    request.session[furnizor] = {
        "state": state,
        "verificator": verificator,
        # on the login page, the "Keep me logged in" box is in the same form
        "pastreaza": bool(request.POST.get("pastreaza")),
        "next": urmatoarea if url_has_allowed_host_and_scheme(urmatoarea, allowed_hosts={request.get_host()}) else "",
    }
    return state, provocare


def flux_intors(request, furnizor, nume):
    """The flow's data, if the provider's answer belongs to it. Otherwise None, with a message
    for the person. Usable once: a second answer with the same state is refused."""
    flux = request.session.pop(furnizor, None)
    if request.GET.get("error"):
        # "access_denied" when the person cancels on the provider's page
        messages.info(request, _("%(furnizor)s sign-in was cancelled. You can log in with your username instead.") % {"furnizor": nume})
        return None
    if not flux or not secrets.compare_digest(request.GET.get("state", ""), flux["state"]):
        messages.error(request, _("That %(furnizor)s sign-in didn't start on this page, or took too long. Try again.") % {"furnizor": nume})
        return None
    return flux


def nume_utilizator_liber(baza):
    """A free username from baza (ana.pop, or a GitHub login), with a number added if it's taken:
    ana.pop2, ana.pop3... It can be changed later in "Your details"."""
    User = get_user_model()
    baza = re.sub(r"[^\w.@+-]", "", baza.lower())[:140] or "utilizator"
    nume, numar = baza, 2
    # "admin" is never given out (lab 7): a GitHub login called admin becomes admin2
    while User.objects.filter(username__iexact=nume).exists() or nume in NUME_REZERVATE:
        nume, numar = f"{baza}{numar}", numar + 1
    return nume


class ContLegatAltfel(Exception):
    """The email belongs to an account already linked to a different account at this provider."""


def gaseste_sau_creeaza(camp, id_extern, email, prenume="", nume="", nume_dorit=""):
    """The account for this person, and whether it was just created.

    camp is the User field with the provider's id for people: "google_id" or "github_id".
    """
    User = get_user_model()
    email = email.lower()

    # 1. Logged in with this provider before: its id for the person is permanent, even if the
    #    email changes.
    utilizator = User.objects.filter(**{camp: id_extern}).first()
    if utilizator:
        return utilizator, False

    # 2. An account with the same email (made with the sign-up form, or with the other provider):
    #    link it, so the person has one account whichever way they log in. Safe because the
    #    provider has verified that the email is theirs.
    utilizator = User.objects.filter(email__iexact=email).first()
    if utilizator:
        if getattr(utilizator, camp):
            raise ContLegatAltfel
        setattr(utilizator, camp, id_extern)
        utilizator.save(update_fields=[camp])
        return utilizator, False

    # 3. New here: an account without a password. The person logs in with the provider, and can
    #    set a password later on the password page. The address fields stay empty until they add them.
    utilizator = User(
        username=nume_utilizator_liber(nume_dorit or email.split("@")[0]),
        email=email,
        first_name=prenume[:150],
        last_name=nume[:150],
        email_confirmat=True,  # the provider has checked it
        limba=get_language(),  # the language of its emails, from now on
        **{camp: id_extern},
    )
    utilizator.set_unusable_password()
    utilizator.save()
    return utilizator, True


def conecteaza(request, flux, nume_furnizor, camp, id_extern, email, **detalii):
    """Finds, links or creates the account, logs the person in, and sends them on.
    detalii: prenume, nume (first and last name), nume_dorit (the username to start from)."""
    try:
        utilizator, nou = gaseste_sau_creeaza(camp, id_extern, email, **detalii)
    except ContLegatAltfel:
        messages.error(
            request,
            _("The account with this email is linked to a different %(furnizor)s account. Log in with your username.") % {
                "furnizor": nume_furnizor,
            },
        )
        return redirect("instruments:login")
    if not utilizator.is_active:
        messages.error(request, _("This account is switched off. Write to us through the contact page."))
        return redirect("instruments:login")
    if utilizator.blocat:
        # lab 8: a moderator blocked it; no way of logging in gets past that
        messages.error(request, _("Your account has been blocked by a moderator, so it can't log in. To ask why, write to %(email)s.") % {
            "email": settings.COMPANY_INFO["email"],
        })
        return redirect("instruments:login")
    if not utilizator.email_confirmat:
        # lab 7: the provider has checked that the email is theirs, so it counts as confirmed
        utilizator.email_confirmat = True
        utilizator.save(update_fields=["email_confirmat"])

    # Logged in as with the login form: the same session, the same "keep me logged in" rule
    login(request, utilizator, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(settings.SESIUNE_PASTRATA if flux["pastreaza"] else 0)
    _salveaza_in_sesiune(request, utilizator)

    nume = utilizator.first_name or utilizator.username
    if nou:
        # nothing else to fill in now: checkout asks for a phone and an address when an order needs them
        messages.success(request, _("Welcome, %(nume)s. Your account is ready.") % {"nume": nume})
    else:
        messages.success(request, _("Welcome back, %(nume)s.") % {"nume": nume})
    return redirect(flux["next"] or "instruments:profil")
