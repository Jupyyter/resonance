"""An account's saved addresses and saved cards, both on "Your details" (/profil/date).

That page lists them (views_conturi.pagina_detalii); the small forms on it come here, and each
action goes back to it, at its own part (#adrese, #carduri), with its message there.

The addresses are rows in the Address table. The cards are kept by Stripe, never here: the site
only asks Stripe for their brand, last four digits and expiry, to show them and offer them at
checkout. Adding one opens Stripe's page, so the card number is typed there too.
"""
import logging

import stripe
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from . import plati
from .forms import AdresaForm
from .views_conturi import pagina_detalii, spre_detalii
from .views_cos import spre_stripe

jurnal = logging.getLogger(__name__)


# ---------- addresses ----------


@login_required
def adresa(request, id=None):
    """/profil/adrese/noua and /profil/adrese/<id>: a new address, or a change to one, sent from
    its window on "Your details". Opened as a page, they show that window there."""
    existenta = get_object_or_404(request.user.addresses, pk=id) if id else None
    if request.method != "POST":
        return redirect(spre_detalii(request, adresa=id or "noua"))
    form = AdresaForm(request.POST, instance=existenta, prefix=f"adresa-{id}" if id else "adresa-noua")
    if not form.is_valid():
        return pagina_detalii(request, form_adresa=form)  # its window opens again, with the notes
    with transaction.atomic():
        noua = form.save(commit=False)
        noua.user = request.user
        if noua.is_default or not request.user.addresses.exclude(pk=noua.pk).exists():
            # one default per account (a constraint in models.py): the others give it up first
            request.user.addresses.exclude(pk=noua.pk).update(is_default=False)
            noua.is_default = True
        noua.save()
    messages.success(request, f"Saved: {noua.label}.", extra_tags="adrese")
    return redirect(spre_detalii(request, "adrese"))


@login_required
@require_POST
def adresa_implicita(request, id):
    aleasa = get_object_or_404(request.user.addresses, pk=id)
    with transaction.atomic():
        request.user.addresses.update(is_default=False)
        aleasa.is_default = True
        aleasa.save(update_fields=["is_default"])
    messages.success(request, f"{aleasa.label} is chosen first at checkout now.", extra_tags="adrese")
    return redirect(spre_detalii(request, "adrese"))


@login_required
@require_POST
def sterge_adresa(request, id):
    aleasa = get_object_or_404(request.user.addresses, pk=id)
    era_implicita = aleasa.is_default
    aleasa.delete()  # the orders sent there keep their own copy of it
    if era_implicita and (urmatoarea := request.user.addresses.first()):
        urmatoarea.is_default = True
        urmatoarea.save(update_fields=["is_default"])
    messages.info(request, f"Deleted: {aleasa.label}.", extra_tags="adrese")
    return redirect(spre_detalii(request, "adrese"))


# ---------- cards ----------


@login_required
@require_POST
def card_nou(request):
    """"Add a card": Stripe's page, which saves it without charging anything. Stripe sends the
    customer back to "Your details" with ?card=salvat or ?card=renuntat (views_conturi.date_cont)."""
    if not plati.configurat():
        return redirect(spre_detalii(request, "carduri"))
    try:
        sesiune = plati.sesiune_card_nou(
            request.user,
            request.build_absolute_uri(spre_detalii(request, card="salvat")),
            request.build_absolute_uri(spre_detalii(request, card="renuntat")),
        )
    except stripe.StripeError:
        jurnal.exception("Stripe didn't open the page for adding a card.")
        messages.error(request, "The card payment service didn't answer. Try again in a minute.", extra_tags="carduri")
        return redirect(spre_detalii(request, "carduri"))
    return spre_stripe(sesiune.url)


@login_required
@require_POST
def sterge_card(request):
    try:
        sters = plati.sterge_card(request.user, request.POST.get("card", ""))
    except stripe.StripeError:
        sters = False
    if sters:
        messages.info(request, "The card is removed. Stripe no longer keeps it for this account.", extra_tags="carduri")
    else:
        messages.error(request, "That card couldn't be removed. Reload the page and try again.", extra_tags="carduri")
    return redirect(spre_detalii(request, "carduri"))
