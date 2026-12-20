"""Sign in with GitHub. The steps every provider shares are in conturi_externe.py; here is what's
GitHub's own.

GitHub has no ID token like Google's. After the one-time code is traded for an access token, the
site asks GitHub's API two things with it, then forgets the token:
- GET /user: the person's GitHub id (permanent), login and name;
- GET /user/emails: their email addresses, and which ones GitHub has verified. This needs the
  user:email scope, the only one the site asks for: it can't read or change anything else.

Setup (the client id and secret, the callback address): docs/github.md.
"""
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from . import conturi_externe as externe

FURNIZOR = "github"
ADRESA_AUTORIZARE = "https://github.com/login/oauth/authorize"
ADRESA_TOKEN = "https://github.com/login/oauth/access_token"
API = "https://api.github.com"
SCOPURI = "user:email"
# GitHub's addresses that only forward to the person (the "keep my email private" ones): not
# addresses we can write to, so never used for an account
ADRESE_ASCUNSE = "@users.noreply.github.com"


@require_POST  # sent by a form with its CSRF token, like logging in with a password
def github_start(request):
    if not externe.configurat(FURNIZOR):
        messages.error(request, _("Sign in with %(furnizor)s isn't set up on this site yet.") % {"furnizor": "GitHub"})
        return redirect("instruments:login")
    state, provocare = externe.porneste(request, FURNIZOR)
    parametri = {
        "client_id": settings.GITHUB_CLIENT_ID,
        "redirect_uri": externe.adresa_inapoi(request, FURNIZOR),
        "scope": SCOPURI,
        "state": state,
        "code_challenge": provocare,
        "code_challenge_method": "S256",
    }
    return redirect(f"{ADRESA_AUTORIZARE}?{urlencode(parametri)}")


def _date_github(request, cod, verificator):
    """Trades the one-time code for an access token, then asks GitHub who the person is.
    Returns two things, as GitHub sends them: the /user answer and the /user/emails list.

    Raises requests.RequestException if GitHub can't be reached or refuses, and KeyError if
    it refuses the code (GitHub answers that with status 200 and an "error" field).
    """
    raspuns = requests.post(
        ADRESA_TOKEN,
        data={
            "client_id": settings.GITHUB_CLIENT_ID,
            "client_secret": settings.GITHUB_CLIENT_SECRET,
            "code": cod,
            "redirect_uri": externe.adresa_inapoi(request, FURNIZOR),
            "code_verifier": verificator,
        },
        headers={"Accept": "application/json"},  # otherwise GitHub answers in form encoding
        timeout=10,
    )
    raspuns.raise_for_status()
    token = raspuns.json()["access_token"]

    antete = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    persoana = requests.get(f"{API}/user", headers=antete, timeout=10)
    persoana.raise_for_status()
    emailuri = requests.get(f"{API}/user/emails", headers=antete, timeout=10)
    emailuri.raise_for_status()
    return persoana.json(), emailuri.json()


def _email_verificat(emailuri):
    """The person's main (primary) email if GitHub verified it, otherwise their first verified
    one. None if GitHub hasn't verified any real address."""
    verificate = [
        e["email"]
        for e in sorted(emailuri, key=lambda e: not e.get("primary"))  # the primary one first
        if e.get("verified") and not e["email"].lower().endswith(ADRESE_ASCUNSE)
    ]
    return verificate[0] if verificate else None


def _prenume_si_nume(nume_complet):
    """GitHub has one "name" field: "Ana Maria Pop" → ("Ana Maria", "Pop"); "Ana" → ("Ana", "")."""
    parti = (nume_complet or "").split()
    if len(parti) < 2:
        return " ".join(parti), ""
    return " ".join(parti[:-1]), parti[-1]


@require_GET
def github_inapoi(request):
    flux = externe.flux_intors(request, FURNIZOR, "GitHub")
    if flux is None:
        return redirect("instruments:login")

    try:
        persoana, emailuri = _date_github(request, request.GET.get("code", ""), flux["verificator"])
        id_github = str(persoana["id"])  # GitHub's permanent id for the person; the login can change
        email = _email_verificat(emailuri)
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        messages.error(request, _("%(furnizor)s didn't confirm who you are. Try again in a minute.") % {"furnizor": "GitHub"})
        return redirect("instruments:login")

    if not email:
        messages.error(
            request,
            _("Your GitHub account has no verified email, so it can't be used to log in here. "
              "Verify one in GitHub's email settings, then try again."),
        )
        return redirect("instruments:login")

    prenume, nume = _prenume_si_nume(persoana.get("name"))
    return externe.conecteaza(
        request,
        flux,
        "GitHub",
        "github_id",
        id_github,
        email,
        prenume=prenume,
        nume=nume,
        nume_dorit=persoana.get("login", ""),  # GitHub's login makes a good username
    )
