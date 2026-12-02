"""Lab 7, task 3: the defences around logging in, and the alerts the site's admins get by email.

Failed logins (a wrong password, or a username with no account) are rows of IncercareLogare, in
the database, so restarting the server doesn't wipe the count. For each username typed:

- only the attempts of the last settings.LOGIN_FEREASTRA_MINUTE (MIN) minutes count; older ones
  are deleted at that username's next attempt;
- the LOGIN_ALERTA_LA-th (K1) in that time: "Logari suspecte" to the admins (the username and the
  IP addresses), and, if the account exists, an email telling its owner to change the password;
- more than LOGIN_SUSPENDARE_PESTE (K2): the account is suspended for LOGIN_SUSPENDARE_MINUTE (T)
  minutes. Its owner gets an email saying until when, with a "cere deblocare" link that sends a
  second email with a one-time link that unlocks it at once;
- a successful login deletes every attempt of that username.

The suspension is lifted when the owner opens that link, or at the first login attempt after T
(nothing runs on a timer). Either way its unlock code goes with it, so an old link can't be reused.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.urls import reverse
from django.utils import timezone

from . import emailuri
from .models import IncercareLogare, cod_aleator

jurnal = logging.getLogger(__name__)

# the "cere deblocare" link in the suspension email: signed, so nobody can make one for another account
SARE_CERERE = "resonance.deblocare.cerere"
# at most one unlock email a minute for an account, however many times the button is pressed
PAUZA_DEBLOCARE = timedelta(minutes=1)


def ip_cerere(request):
    return getattr(request, "ip_client", None) or request.META.get("REMOTE_ADDR")  # IpMiddleware sets the first


def _cont(username):
    return get_user_model().objects.filter(username=username).first() if username else None


# ---------- before checking the password ----------


def cont_suspendat(username):
    """The account with this username if it's suspended right now, else None.

    A suspension whose time is over is lifted here: the lab wants it lifted when the person tries
    to log in again and the time has passed."""
    utilizator = _cont(username)
    if utilizator is None or utilizator.suspendat_pana_la is None:
        return None
    if utilizator.suspendat:
        return utilizator
    ridica_suspendarea(utilizator)
    jurnal.info("The suspension of %s ran out; lifted at its next login attempt.", utilizator.username)
    return None


def ridica_suspendarea(utilizator):
    """Ends the suspension, and with it the unlock link and the count of failed attempts."""
    utilizator.suspendat_pana_la = None
    utilizator.cod_deblocare = None
    utilizator.cod_deblocare_trimis_la = None
    utilizator.save(update_fields=["suspendat_pana_la", "cod_deblocare", "cod_deblocare_trimis_la"])
    IncercareLogare.objects.filter(username=utilizator.username).delete()


# ---------- after checking it ----------


def logare_reusita(username):
    """The right password: the failed attempts before it don't count any more (lab 7)."""
    IncercareLogare.objects.filter(username=username).delete()


def logare_esuata(request, username):
    """Counts a failed login. At K1 the alerts go out; over K2 the account is suspended.
    Returns the account if this attempt suspended it, so the page can say so."""
    acum = timezone.now()
    username = username[:150]
    ip = ip_cerere(request)
    # the attempts too old to matter are deleted now, at this username's next attempt (lab 7)
    IncercareLogare.objects.filter(username=username, data__lt=acum - timedelta(minutes=settings.LOGIN_FEREASTRA_MINUTE)).delete()
    IncercareLogare.objects.create(username=username, ip=ip, data=acum)
    incercari = IncercareLogare.objects.filter(username=username)
    numar = incercari.count()
    utilizator = _cont(username)

    if numar == settings.LOGIN_ALERTA_LA:
        adrese = sorted({a for a in incercari.values_list("ip", flat=True) if a})
        # WARNING (lab 7, task 4): someone may be guessing a password
        jurnal.warning("Suspicious logins: %d failed for %r in %d minutes, from %s.",
                       numar, username, settings.LOGIN_FEREASTRA_MINUTE, ", ".join(adrese) or "unknown addresses")
        emailuri.catre_admini(
            "Logari suspecte",
            [
                f"Someone failed to log in {numar} times in under {settings.LOGIN_FEREASTRA_MINUTE} minutes with the same username.",
                "The owner of the account was asked to change the password." if utilizator else
                "There's no account with this username: someone may be trying names to find one.",
            ],
            detalii=[
                ("Username", username),
                ("IP address", ip or "unknown"),
                ("All the IP addresses", ", ".join(adrese) or "unknown"),
                ("Failed attempts", numar),
                ("Suspended after", f"{settings.LOGIN_SUSPENDARE_PESTE + 1} attempts"),
            ],
        )
        if utilizator is not None:
            emailuri.alerta_parola(utilizator, numar, ip)

    if numar > settings.LOGIN_SUSPENDARE_PESTE and utilizator is not None and not utilizator.suspendat:
        suspenda(utilizator)
        return utilizator
    return None


def suspenda(utilizator):
    utilizator.suspendat_pana_la = timezone.now() + timedelta(minutes=settings.LOGIN_SUSPENDARE_MINUTE)
    utilizator.cod_deblocare = None
    utilizator.save(update_fields=["suspendat_pana_la", "cod_deblocare"])
    # WARNING (lab 7, task 4): an account is under attack, and its owner is locked out for a while
    jurnal.warning("Account %s suspended until %s after %d failed logins.", utilizator.username,
                   f"{timezone.localtime(utilizator.suspendat_pana_la):%d.%m.%Y %H:%M}", settings.LOGIN_SUSPENDARE_PESTE + 1)
    emailuri.cont_suspendat(utilizator, emailuri.adresa_completa(reverse("instruments:cere_deblocare", args=[token_cerere(utilizator)])))


# ---------- unlocking by email ----------


def token_cerere(utilizator):
    """What the "cere deblocare" link carries: the account and its suspension, signed with SECRET_KEY.
    It stops working when that suspension ends: a later one has another end, so another token."""
    return signing.dumps({"id": utilizator.pk, "pana": utilizator.suspendat_pana_la.timestamp()}, salt=SARE_CERERE)


def cont_din_token(token):
    """The suspended account a "cere deblocare" link is for, or None if it's forged or out of date."""
    try:
        date = signing.loads(token, salt=SARE_CERERE)
    except signing.BadSignature:
        return None
    utilizator = get_user_model().objects.filter(pk=date.get("id")).first()
    if utilizator is None or not utilizator.suspendat or utilizator.suspendat_pana_la.timestamp() != date.get("pana"):
        return None
    return utilizator


def trimite_deblocare(utilizator):
    """Emails the one-time unlock link to a suspended account. "trimis" if sent, "recent" if one went
    out in the last minute (the button pressed twice), None if it isn't suspended any more."""
    if not utilizator.suspendat:
        return None
    acum = timezone.now()
    if utilizator.cod_deblocare and utilizator.cod_deblocare_trimis_la and acum - utilizator.cod_deblocare_trimis_la < PAUZA_DEBLOCARE:
        return "recent"
    utilizator.cod_deblocare = cod_aleator()  # a new one each time: an older email's link stops working
    utilizator.cod_deblocare_trimis_la = acum
    utilizator.save(update_fields=["cod_deblocare", "cod_deblocare_trimis_la"])
    emailuri.deblocare(utilizator)
    return "trimis"


def deblocheaza(cod):
    """The link of the unlock email. Returns the account it unlocked, or None: no such code (used
    already, or replaced by a newer email), or the suspension is over anyway."""
    utilizator = get_user_model().objects.filter(cod_deblocare=cod).first() if cod else None
    if utilizator is None:
        return None
    if not utilizator.suspendat:
        ridica_suspendarea(utilizator)  # over by itself: the code dies with it
        return None
    ridica_suspendarea(utilizator)  # the code is used now: the same link won't work twice
    jurnal.info("Account %s unlocked by its owner, with the link of the unlock email.", utilizator.username)
    return utilizator


# ---------- someone signing up as "admin" ----------


def inregistrare_admin(request, email):
    """Lab 7: a sign-up with the username "admin" (refused by the form). The admins get the email
    address it was tried with."""
    ip = ip_cerere(request)
    # WARNING (lab 7, task 4): someone is trying to pass for the site's administrator
    jurnal.warning("Someone tried to sign up as admin, with the email %r, from %s.", email, ip)
    emailuri.catre_admini(
        "cineva incearca sa ne preia site-ul",
        ["Someone tried to sign up with the username \"admin\". The sign-up was refused."],
        detalii=[("Email address", email or "none typed"), ("IP address", ip or "unknown")],
    )
