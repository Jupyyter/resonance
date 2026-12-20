"""The shop's emails: about orders (confirmed, shipped, delivered...), about accounts (the welcome
email with its confirmation link, the security alerts, blocking), and to the site's admins.

Every email to a customer goes in two versions in one message: HTML, which mail apps show, and
plain text, for the ones that can't (spam filters also trust a message more when it has both).
The order emails share one layout, emailuri/comanda.html and .txt, the account emails another,
emailuri/cont.html and .txt; each function here only gives it a subject, a heading, a few
paragraphs and the button. Every HTML version shows the shop's logo, carried inside the email.

Where they go: settings.MAILERS. With an email account in .env, a real mail server sends them
(docs/email.md); without one, they're printed in the terminal that runs the server.

Their language (docs/limbi.md): an order's emails are in the language the site was in when it was
placed (Order.limba), an account's in the account's (User.limba). Most are sent with no page open,
so it can't come from one: in_limba_lui, below, puts it in place while the email is made. The
admins' alerts are always in English.
"""
import email.policy
import functools
import logging
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, mail_admins
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from .vocabular import minute

jurnal = logging.getLogger(__name__)

# The logo in every HTML email (lab 7): a PNG, because mail apps don't draw SVG
LOGO = Path(__file__).resolve().parent / "static" / "imagini" / "logo-email.png"
CID_LOGO = "logo@resonance"


class EmailCuLogo(EmailMultiAlternatives):
    """An email whose HTML version shows the shop's logo.

    The picture travels inside the email, next to the HTML, which points to it with
    src="cid:logo@resonance" (a multipart/related part, RFC 2387). A link to the site's own copy
    wouldn't do: mail apps load pictures from the internet, and 127.0.0.1 is only this computer."""

    def message(self, *, policy=email.policy.default):
        mesaj = super().message(policy=policy)
        html = mesaj.get_body(preferencelist=("html",))
        if html is not None:
            # turns the HTML part into a multipart/related one: the HTML, then the picture
            html.add_related(
                LOGO.read_bytes(), maintype="image", subtype="png",
                cid=f"<{CID_LOGO}>", disposition="inline", filename="resonance.png",
            )
        return mesaj


def in_limba_lui(functie):
    """For the functions whose first argument is an order or an account: everything in them (the
    texts, the dates, the numbers, the templates) is in its language."""

    @functools.wraps(functie)
    def cu_limba(destinatar, *args, **kwargs):
        with translation.override(destinatar.limba):
            return functie(destinatar, *args, **kwargs)

    return cu_limba


def firma():
    """The shop's details (settings.COMPANY_INFO), the opening hours in the current language."""
    return {**settings.COMPANY_INFO, "opening_hours": _(settings.COMPANY_INFO["opening_hours"])}


def adresa_completa(cale):
    """A path of the site as a full address, for a link in an email: /comanda/... → http://..."""
    return settings.SITE_URL + cale


def cand(moment):
    """A moment as an email says it: "today, 14:32", or "Friday 27 November, 09:15"."""
    local = timezone.localtime(moment)
    if local.date() == timezone.localdate():
        return _("today, %(ora)s") % {"ora": f"{local:%H:%M}"}
    return f"{date_format(local, 'l j F')}, {local:%H:%M}"


def ziua(moment):
    """When a courier should come: only the day, "Friday 18 December", as nobody can tell the minute.
    With the deliveries sped up (settings.DELIVERY_SPEED) it's a few minutes away: then like cand()."""
    if settings.DELIVERY_SPEED > 1:
        return cand(moment)
    return date_format(timezone.localtime(moment), "l j F")


def trimite(catre, subiect, sablon, context, atasamente=()):
    """Sends one email, in its HTML and text versions. Returns True if the mail server took it.
    atasamente: files to attach, as (name, bytes, MIME type): the invoice's PDF (lab 10).

    A mail server that refuses it or doesn't answer is written to the log, not raised: an order
    mustn't fail, or a payment be lost, because its email couldn't go out. Without an address (a
    visitor's order from the site's lab version), there's nobody to send it to."""
    if not catre:
        return False
    context = {"companie": firma(), "site": settings.SITE_URL, "logo": True, **context}
    text = render_to_string(f"instruments/emailuri/{sablon}.txt", context)
    html = render_to_string(f"instruments/emailuri/{sablon}.html", context)
    mesaj = EmailCuLogo(subiect, text, None, [catre])
    mesaj.attach_alternative(html, "text/html")
    for nume, continut, tip in atasamente:
        mesaj.attach(nume, continut, tip)
    try:
        mesaj.send()
    except Exception:  # smtplib.SMTPException, or OSError when there's no network: logged, not raised
        # ERROR (lab 7, task 4): the customer is left without the email, so someone should look
        jurnal.exception("Couldn't send the email %r to %s", subiect, catre)
        return False
    return True


def estimare(comanda):
    """When the order should arrive (livrare.estimare). Imported here, not at the top of the file:
    livrare imports this module, and two modules can't both import each other first."""
    from .livrare import estimare as _estimare

    return _estimare(comanda)


def despre_comanda(comanda, subiect, titlu, paragrafe, buton="", cu_detalii=True):
    """An email about an order, in the shared layout: the heading, the paragraphs, a button to
    the order's page, then (cu_detalii) what's in it, the total and where it goes."""
    comanda = type(comanda).objects.prefetch_related("items__instrument").get(pk=comanda.pk)
    return trimite(comanda.email, subiect, "comanda", {
        "comanda": comanda,
        "titlu": titlu,
        "paragrafe": paragrafe,
        "buton": buton or _("See your order"),
        "link": adresa_completa(comanda.link_secret()),
        "cu_detalii": cu_detalii,
        "estimare": estimare(comanda),
        # a guest gets the offer of an account, with the order already in it
        "link_cont": None if comanda.user_id else adresa_completa(f"/inregistrare?comanda={comanda.cod}"),
    })


# ---------- one function per moment ----------
# Each is in the order's own language (in_limba_lui). An order is always named by its number,
# RES-4831-7059, the one on its page and on its invoice.


def _platita_cu(comanda):
    """ "You paid €903.54 by card (Visa •••• 4242)." In the order's currency, like every amount here."""
    if comanda.card:
        return _("You paid %(suma)s by card (%(card)s).") % {"suma": comanda.total_scris(), "card": comanda.card}
    return _("You paid %(suma)s by card.") % {"suma": comanda.total_scris()}


@in_limba_lui
def confirmata(comanda):
    sosire = estimare(comanda)
    if comanda.by_courier:
        cum = _("It should arrive %(cand)s.") % {"cand": ziua(sosire)} if sosire else ""
    else:
        cum = _("It should be ready to collect %(cand)s.") % {"cand": cand(sosire)} if sosire else ""
    if comanda.paid_at or not comanda.by_courier:
        plata = _platita_cu(comanda)
    else:
        plata = _("You'll pay the courier %(suma)s in cash when it arrives.") % {"suma": comanda.total_scris()}
    return despre_comanda(comanda, _("Order %(numar)s is confirmed") % {"numar": comanda.numar}, _("Thank you for your order"), [
        _("Order %(numar)s is confirmed. Our workshop checks and sets up every instrument before it leaves.") % {
            "numar": comanda.numar,
        } + (f" {cum}" if cum else ""),
        plata,
        _("We'll email you at every step, and the order's page shows where it is at any time."),
    ])


@in_limba_lui
def expediata(comanda):
    sosire = estimare(comanda)
    return despre_comanda(comanda, _("Order %(numar)s is on its way") % {"numar": comanda.numar}, _("Your order is on its way"), [
        _("We've handed your order to the courier.")
        + (" " + _("It should arrive %(cand)s.") % {"cand": ziua(sosire)} if sosire else ""),
        _("Follow its journey on the order's page."),
    ], buton=_("Track your order"), cu_detalii=False)


@in_limba_lui
def in_livrare(comanda):
    text = _("Your order is out for delivery in %(oras)s. The courier will call %(telefon)s before coming.") % {
        "oras": comanda.delivery_city, "telefon": comanda.phone,
    }
    if comanda.paid_at is None:
        text += " " + _("Have %(suma)s ready for the courier, in cash.") % {"suma": comanda.total_scris()}
    return despre_comanda(comanda, _("Order %(numar)s arrives today") % {"numar": comanda.numar}, _("Arriving today"), [text],
                          buton=_("Track your order"), cu_detalii=False)


@in_limba_lui
def livrata(comanda):
    return despre_comanda(comanda, _("Order %(numar)s was delivered") % {"numar": comanda.numar}, _("Your order has arrived"), [
        _("Your order was delivered. We hope it sounds as good as it did in our workshop."),
        _("Changed your mind? You can send it back until %(data)s, from the order's page, and get all your money back.") % {
            "data": date_format(timezone.localtime(comanda.termen_retur), "j F Y"),
        },
    ], cu_detalii=False)


@in_limba_lui
def gata_de_ridicare(comanda):
    companie = firma()
    return despre_comanda(comanda, _("Order %(numar)s is ready to collect") % {"numar": comanda.numar}, _("Ready to collect"), [
        _("Your order is ready at our shop, %(adresa)s.") % {"adresa": companie["address"]},
        _("Opening hours: %(program)s. Bring the order number, %(numar)s.") % {
            "program": companie["opening_hours"], "numar": comanda.numar,
        },
    ])


@in_limba_lui
def anulata(comanda):
    if comanda.status == comanda.Status.REFUNDED:
        date_ = {"suma": comanda.total_scris(), "card": comanda.card}
        bani = " ".join([
            _("%(suma)s are on their way back to your card (%(card)s).") % date_ if comanda.card
            else _("%(suma)s are on their way back to your card.") % date_,
            _("Banks take 5 to 10 working days to show it."),
        ])
    else:
        bani = _("Nothing was charged.")
    return despre_comanda(comanda, _("Order %(numar)s is cancelled") % {"numar": comanda.numar}, _("Your order is cancelled"), [
        _("Order %(numar)s is cancelled, as you asked.") % {"numar": comanda.numar} + f" {bani}",
    ])


@in_limba_lui
def retur_inceput(comanda):
    return despre_comanda(comanda, _("Return of order %(numar)s") % {"numar": comanda.numar}, _("Your return has started"), [
        _("Pack the instrument the way it arrived. A courier will come to %(oras)s to collect it; you don't pay anything for it.") % {
            "oras": comanda.delivery_city or _("your address"),
        },
        _("Once it's back in our workshop and checked, we refund you, and email you."),
    ], buton=_("Follow your return"), cu_detalii=False)


@in_limba_lui
def rambursata(comanda):
    date_ = {"suma": comanda.total_scris(), "card": comanda.card, "iban": iban_ascuns(comanda.refund_iban)}
    if comanda.payment_method == comanda.Payment.CARD:
        bani = " ".join([
            _("We've sent %(suma)s back to your card (%(card)s).") % date_ if comanda.card
            else _("We've sent %(suma)s back to your card.") % date_,
            _("Banks take 5 to 10 working days to show it on your statement."),
        ])
    else:
        bani = " ".join([
            _("We've sent %(suma)s back by bank transfer to %(iban)s.") % date_,
            _("It reaches your account in 1 or 2 working days."),
        ])
    return despre_comanda(comanda, _("Refund for order %(numar)s") % {"numar": comanda.numar}, _("Your refund is on its way"), [
        _("Your return arrived and was checked.") + f" {bani}",
    ], buton=_("See the refund"))


@in_limba_lui
def link_comanda(comanda):
    """For a guest who asked for their order's link again (the "Track an order" page)."""
    return despre_comanda(comanda, _("Your order %(numar)s at %(firma)s") % {"numar": comanda.numar, "firma": settings.COMPANY_INFO["name"]},
                          _("Order %(numar)s") % {"numar": comanda.numar}, [
        _("Here's the link to your order, as you asked. It shows where the order is and what you can do with it."),
        _("Keep this email: anyone with the link can see the order."),
    ], cu_detalii=False)


def iban_ascuns(iban):
    """RO49AAAA1B31007593840000 → RO49 •••• 0000: enough to recognise, not enough to copy."""
    return f"{iban[:4]} •••• {iban[-4:]}" if iban else _("your account")


# ---------- accounts (lab 7 and lab 8) ----------
# Each in the account's language (in_limba_lui).


def despre_cont(utilizator, subiect, titlu, paragrafe, buton=None, link=None, nota="", de_ce=""):
    """An email about an account, in the account layout (emailuri/cont.html and .txt)."""
    return trimite(utilizator.email, subiect, "cont", {
        "utilizator": utilizator,
        "titlu": titlu,
        "paragrafe": paragrafe,
        "buton": buton,
        "link": link,
        "nota": nota,
        "de_ce": de_ce or _("You get this email because of your account at %(firma)s.") % {"firma": settings.COMPANY_INFO["name"]},
    })


@in_limba_lui
def confirmare_email(utilizator):
    """The welcome email of a new account, with the link that confirms its email (lab 7). Its own
    template, emailuri/confirmare.html and .txt: the welcome, the names, the username, the link."""
    subiect = _("Welcome to %(firma)s: confirm your email") % {"firma": settings.COMPANY_INFO["name"]}
    return trimite(utilizator.email, subiect, "confirmare", {
        "utilizator": utilizator,
        "link": adresa_completa(reverse("instruments:confirma_mail", args=[utilizator.cod])),
        "ore": settings.CONFIRMARE_EMAIL_ORE,
    })


@in_limba_lui
def alerta_parola(utilizator, incercari, ip):
    """Lab 7: K1 failed logins on this account in a short time. Probably someone guessing."""
    return despre_cont(
        utilizator,
        _("Someone is trying to log in to your account"),
        _("Change your password"),
        [
            _("Someone tried to log in to your account %(incercari)s times in the last %(minute)s, "
              "with the wrong password, from the IP address %(ip)s.") % {
                "incercari": incercari, "minute": minute(settings.LOGIN_FEREASTRA_MINUTE), "ip": ip or "?",
            },
            _("If it was you, there's nothing to do. If it wasn't, someone may be guessing your password: "
              "choose a new one, one you don't use anywhere else."),
        ],
        buton=_("Choose a new password"),
        link=adresa_completa(reverse("instruments:parola_uitata")),
        nota=_("After %(parole)s wrong passwords, the account is suspended for %(minute)s, to stop the guessing.") % {
            "parole": settings.LOGIN_SUSPENDARE_PESTE, "minute": minute(settings.LOGIN_SUSPENDARE_MINUTE),
        },
    )


def ora(moment):
    return date_format(timezone.localtime(moment), "j F Y, H:i")


@in_limba_lui
def cont_suspendat(utilizator, link_cerere):
    """Lab 7: more than K2 failed logins: suspended until suspendat_pana_la. Its link asks for the
    unlock email; in Romanian its text is the lab's, "cere deblocare"."""
    return trimite(utilizator.email, _("Your account is suspended for a while"), "suspendat", {
        "utilizator": utilizator,
        "pana_la": ora(utilizator.suspendat_pana_la),
        "incercari": settings.LOGIN_SUSPENDARE_PESTE + 1,
        "link_cerere": link_cerere,
    })


@in_limba_lui
def deblocare(utilizator):
    """Lab 7: the unlock email, with its one-time link."""
    return despre_cont(
        utilizator,
        _("Unlock your account"),
        _("Unlock your account"),
        [
            _("You asked to unlock your account, suspended after too many wrong passwords."),
            _("The button below unlocks it now. It works once, and only until %(data)s, "
              "when the account unlocks by itself anyway.") % {"data": ora(utilizator.suspendat_pana_la)},
        ],
        buton=_("Unlock my account"),
        link=adresa_completa(reverse("instruments:deblocare", args=[utilizator.cod_deblocare])),
        nota=_("If you didn't ask for this, someone typed your username on the login page. Your password "
               "wasn't guessed: the account was suspended before that could happen."),
    )


@in_limba_lui
def cont_blocat(utilizator):
    """Lab 8: a moderator blocked the account."""
    companie = settings.COMPANY_INFO
    return despre_cont(
        utilizator,
        _("Your account is blocked"),
        _("Your account is blocked"),
        [
            _("A moderator of %(firma)s blocked your account on %(data)s. While it's blocked, you can't log in.") % {
                "firma": companie["name"], "data": ora(utilizator.data_blocarii),
            },
            _("Your orders keep going as usual, and their links in our emails still work. To ask why, "
              "or to have it unblocked, write to %(email)s.") % {"email": companie["email"]},
        ],
    )


@in_limba_lui
def cont_deblocat(utilizator):
    """Lab 8: unblocked."""
    return despre_cont(
        utilizator,
        _("Your account is unblocked"),
        _("Your account is unblocked"),
        [_("A moderator unblocked your account. You can log in again, as before.")],
        buton=_("Log in"),
        link=adresa_completa(reverse("instruments:login")),
    )


# ---------- to the site's admins (lab 7, task 3) ----------


def catre_admini(subiect, paragrafe, detalii=(), eroare=""):
    """Emails every address in settings.ADMINS, with mail_admins(), in text and in HTML. In the HTML
    the subject is repeated as a red heading, and the error, if any, has a red background.

    detalii: (name, value) pairs shown as a table. Returns True if the mail server took it.

    Always in English, with the subjects the lab dictates, whatever language the visitor who set it
    off has the site in."""
    try:
        with translation.override("en"):
            context = {"subiect": subiect, "paragrafe": paragrafe, "detalii": detalii, "eroare": eroare,
                       "companie": settings.COMPANY_INFO, "site": settings.SITE_URL, "moment": ora(timezone.now())}
            mail_admins(
                subiect,
                render_to_string("instruments/emailuri/admin.txt", context),
                html_message=render_to_string("instruments/emailuri/admin.html", context),
            )
    except Exception:
        # CRITICAL (lab 7, task 4): a security alert or an error report that reached nobody
        jurnal.critical("The admins' email %r couldn't be sent; nobody was told.", subiect, exc_info=True)
        return False
    return True
