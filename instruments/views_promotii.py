"""Lab 7, task 2: /promotii, where staff make a promotion and email it, and the link in those
emails that stops them. The work is in promotii.py.

/promotii needs the permission to add promotions (instruments.add_promotie): Administratori_site
have it, and the admin can give it to anyone. Everyone else gets the 403 page (lab 8).
"""
import logging
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone

from . import promotii
from .forms import PromotieForm
from .interzis import raspuns_403
from .models import Promotie

jurnal = logging.getLogger(__name__)


def promotii_pagina(request):
    if not request.user.has_perm("instruments.add_promotie"):
        return raspuns_403(request, "Eroare promoții", "Nu ai voie să trimiți promoții.")
    if request.method == "POST":
        form = PromotieForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                promotie = form.save(commit=False)
                promotie.data_creare = timezone.now()
                promotie.data_expirare = promotie.data_creare + timedelta(days=form.cleaned_data["zile"])
                promotie.save()
                form.save_m2m()  # the categories, once the promotion has an id
            try:
                pe_categorii = promotii.trimite(promotie)
            except Exception:  # the mail server refused, or there's no network: the promotion stays saved
                jurnal.exception("The emails of promotion %r couldn't be sent.", promotie.nume)
                messages.error(request, f"{promotie.nume} is saved, but its emails couldn't be sent: the mail server didn't take them.")
                return redirect("instruments:promotii")
            cu = ", ".join(f"{c.name}: {n}" for c, n in pe_categorii.items() if n)
            fara = sum(1 for n in pe_categorii.values() if not n)
            if promotie.trimise:
                rest = f" No account qualified in the other {fara} categor{'ies' if fara != 1 else 'y'}." if fara else ""
                messages.success(request, f"{promotie.nume} is saved, and {promotie.trimise} email{'s' if promotie.trimise != 1 else ''} "
                                          f"went out ({cu}).{rest}")
            else:
                messages.warning(request, f"{promotie.nume} is saved, but nobody qualifies for it yet: no account "
                                          f"looked at {promotie.vizualizari_minime} or more instruments of those categories lately.")
            return redirect("instruments:promotii")
        messages.error(request, "The promotion wasn't saved. The notes next to the fields say what to change.")
    else:
        form = PromotieForm()
    return render(request, "instruments/promotii.html", {
        "form": form,
        "promotii": Promotie.objects.prefetch_related("categorii")[:10],
        "acum": timezone.now(),
    })


def dezabonare(request, token):
    """The link at the end of every promotion's email: no more offers for that account, no login needed."""
    utilizator = promotii.cont_din_dezabonare(token)
    if utilizator is not None and utilizator.primeste_oferte:
        utilizator.primeste_oferte = False
        utilizator.save(update_fields=["primeste_oferte"])
    return render(request, "instruments/dezabonare.html", {"utilizator": utilizator}, status=200 if utilizator else 404)
