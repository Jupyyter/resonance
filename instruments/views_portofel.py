"""An account's saved addresses and saved cards, both on "Your details" (/profil/date).

That page lists them (views_conturi.pagina_detalii); the small forms on it come here, and each
action goes back to it, at its own part (#adrese, #carduri), with its message there. An action sent
from a part's window ("See all") opens that window again (inapoi_la).

The addresses are rows in the Address table. The cards are kept by Stripe, never here: the site
only asks Stripe for their brand, last four digits and expiry, to show them and offer them at
checkout. Adding one opens Stripe's page, so the card number is typed there too.
"""
import logging

import stripe
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import plati
from .forms import AdresaForm
from .views_conturi import CHEIE_ADRESA, _salveaza_in_sesiune, din_panou, inapoi_la, spre_detalii
from .views_cos import spre_stripe

jurnal = logging.getLogger(__name__)


# ---------- addresses ----------



def _inapoi_la_adrese(request):
    """Back to the addresses, after one changed. The profile page shows the default one from the
    session's copy of the account (views_conturi.date_sesiune), so that copy is made again first."""
    _salveaza_in_sesiune(request, request.user)
    return redirect(inapoi_la(request, "adrese"))

@login_required
def adresa(request, id=None):
    """/profil/adrese/noua and /profil/adrese/<id>: a new address, or a change to one, sent from
    the addresses' window on "Your details". Opened as a page, they show that window there, at it."""
    existenta = get_object_or_404(request.user.addresses, pk=id) if id else None
    if request.method != "POST":
        return redirect(spre_detalii(request, adresa=id or "noua"))
    form = AdresaForm(request.POST, instance=existenta, prefix=f"adresa-{id}" if id else "adresa-noua")
    if not form.is_valid():
        # back to /profil/date, whose window opens again at this form, with what was typed and the notes
        # (the address in the browser stays /profil/date, and reloading doesn't send the form again)
        date = {k: v for k, v in request.POST.items() if k != "csrfmiddlewaretoken"}
        request.session[CHEIE_ADRESA] = {"id": id or "noua", "date": date, "din_lista": din_panou(request, "adrese")}
        return redirect(spre_detalii(request))
    with transaction.atomic():
        noua = form.save(commit=False)
        noua.user = request.user
        if noua.is_default or not request.user.addresses.exclude(pk=noua.pk).exists():
            # one default per account (a constraint in models.py): the others give it up first
            request.user.addresses.exclude(pk=noua.pk).update(is_default=False)
            noua.is_default = True
        noua.save()
    messages.success(request, _("Saved: %(eticheta)s.") % {"eticheta": noua.label}, extra_tags="adrese")
    return _inapoi_la_adrese(request)


@login_required
@require_POST
def adresa_implicita(request, id):
    aleasa = get_object_or_404(request.user.addresses, pk=id)
    with transaction.atomic():
        request.user.addresses.update(is_default=False)
        aleasa.is_default = True
        aleasa.save(update_fields=["is_default"])
    messages.success(request, _("%(eticheta)s is chosen first at checkout now.") % {"eticheta": aleasa.label}, extra_tags="adrese")
    return _inapoi_la_adrese(request)


@login_required
@require_POST
def sterge_adresa(request, id):
    aleasa = get_object_or_404(request.user.addresses, pk=id)
    era_implicita = aleasa.is_default
    aleasa.delete()  # the orders sent there keep their own copy of it
    if era_implicita and (urmatoarea := request.user.addresses.first()):
        urmatoarea.is_default = True
        urmatoarea.save(update_fields=["is_default"])
    messages.info(request, _("Deleted: %(eticheta)s.") % {"eticheta": aleasa.label}, extra_tags="adrese")
    return _inapoi_la_adrese(request)


# ---------- cards ----------


@login_required
@require_POST
def card_nou(request):
    """"Add a card": Stripe's page, which saves it without charging anything. Stripe sends the
    customer back to "Your details" with ?card=salvat or ?card=renuntat (views_conturi.date_cont).

    With in_pagina=1 (carduri.js, when settings.STRIPE_PUBLISHABLE_KEY allows it), the same page is
    made to sit inside the cards' window: the answer is JSON, its client_secret for Stripe.js."""
    in_pagina = request.POST.get("in_pagina") == "1" and plati.cheie_publica()
    if not plati.configurat():
        return redirect(spre_detalii(request, "carduri"))
    # sent from the cards' window: Stripe brings toate=carduri back, and date_cont opens the window again
    toate = {"toate": "carduri"} if din_panou(request, "carduri") else {}
    salvat = request.build_absolute_uri(spre_detalii(request, card="salvat", **toate))
    try:
        if in_pagina:
            sesiune = plati.sesiune_card_nou(request.user, salvat)
            return JsonResponse({"clientSecret": sesiune.client_secret})
        sesiune = plati.sesiune_card_nou(
            request.user, salvat, request.build_absolute_uri(spre_detalii(request, card="renuntat", **toate)),
        )
    except stripe.StripeError:
        jurnal.exception("Stripe didn't open the page for adding a card.")
        if in_pagina:  # the window offers Stripe's own page instead
            return JsonResponse({"eroare": _("Stripe didn't answer.")}, status=502)
        messages.error(request, _("The card payment service didn't answer. Try again in a minute."), extra_tags="carduri")
        return redirect(inapoi_la(request, "carduri"))
    return spre_stripe(sesiune.url)


@login_required
@require_POST
def sterge_card(request):
    try:
        sters = plati.sterge_card(request.user, request.POST.get("card", ""))
    except stripe.StripeError:
        sters = False
    if sters:
        messages.info(request, _("The card is removed. Stripe no longer keeps it for this account."), extra_tags="carduri")
    else:
        messages.error(request, _("That card couldn't be removed. Reload the page and try again."), extra_tags="carduri")
    return redirect(inapoi_la(request, "carduri"))
