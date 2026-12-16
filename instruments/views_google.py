"""Sign in with Google. The steps every provider shares are in conturi_externe.py; here is what's
Google's own: its addresses, and how it says who the person is.

After the one-time code is traded for tokens, Google answers with an ID token: a message signed by
Google saying who the person is. Its signature is checked with Google's public keys (google-auth).

Setup (the client id and secret, the redirect addresses): docs/google.md.
"""
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as CerereGoogle
from google.oauth2 import id_token

from . import conturi_externe as externe

FURNIZOR = "google"
ADRESA_AUTORIZARE = "https://accounts.google.com/o/oauth2/v2/auth"
ADRESA_TOKEN = "https://oauth2.googleapis.com/token"
# What the site asks Google for: who the person is (openid), their email, and their name
SCOPURI = "openid email profile"


@require_POST  # sent by a form with its CSRF token, like logging in with a password
def google_start(request):
    if not externe.configurat(FURNIZOR):
        messages.error(request, _("Sign in with %(furnizor)s isn't set up on this site yet.") % {"furnizor": "Google"})
        return redirect("instruments:login")
    state, provocare = externe.porneste(request, FURNIZOR)
    parametri = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": externe.adresa_inapoi(request, FURNIZOR),
        "response_type": "code",
        "scope": SCOPURI,
        "state": state,
        "code_challenge": provocare,
        "code_challenge_method": "S256",
        "prompt": "select_account",  # always let the person choose the account
    }
    return redirect(f"{ADRESA_AUTORIZARE}?{urlencode(parametri)}")


def _date_google(request, cod, verificator):
    """Trades the one-time code for the ID token, checks it, and returns what it says.

    Raises requests.RequestException if Google can't be reached or refuses the code, and
    ValueError or GoogleAuthError if the token isn't valid.
    """
    raspuns = requests.post(
        ADRESA_TOKEN,
        data={
            "code": cod,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": externe.adresa_inapoi(request, FURNIZOR),
            "grant_type": "authorization_code",
            "code_verifier": verificator,
        },
        timeout=10,
    )
    raspuns.raise_for_status()
    # Checks Google's signature, that the token is for this site (audience = our client id),
    # that Google issued it, and that it hasn't expired. Returns the token's fields ("claims").
    return id_token.verify_oauth2_token(
        raspuns.json()["id_token"], CerereGoogle(), settings.GOOGLE_CLIENT_ID, clock_skew_in_seconds=10
    )


@require_GET
def google_inapoi(request):
    flux = externe.flux_intors(request, FURNIZOR, "Google")
    if flux is None:
        return redirect("instruments:login")

    try:
        date = _date_google(request, request.GET.get("code", ""), flux["verificator"])
    except (requests.RequestException, ValueError, KeyError, GoogleAuthError):
        messages.error(request, _("%(furnizor)s didn't confirm who you are. Try again in a minute.") % {"furnizor": "Google"})
        return redirect("instruments:login")

    if not date.get("email_verified"):
        messages.error(request, _("Your Google account's email isn't verified, so it can't be used to log in here."))
        return redirect("instruments:login")

    return externe.conecteaza(
        request,
        flux,
        "Google",
        "google_id",
        date["sub"],  # Google's permanent id for the person
        date["email"],
        prenume=date.get("given_name", ""),
        nume=date.get("family_name", ""),
    )
