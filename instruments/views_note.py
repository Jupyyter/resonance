"""Lab 11, task 2: the page the rating email's stars lead to, /nota/<key>?nota=<1 to 5>.

All five stars lead here; only the parameter differs. The key (note.cheie) says whose rating it
is and for which instrument, signed, so the reader of the email doesn't need to log in.

Opening the link shows the rating, with the instrument, ready to send: the star that was clicked
is chosen, and another can still be picked. "Send my rating" saves it (a POST). Not saved by the
link alone: some mail services open every link of an email to check it for viruses, and that
would rate everything 1 star before the customer reads it.
"""
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from . import note
from .models import Instrument, Nota, User


def _negasit(request):
    return render(request, "instruments/eroare.html", {
        "titlu": _("This rating link doesn't work"),
        "text": _("It may have been changed or cut short. Open it again from the email, whole."),
    }, status=404)


def nota(request, cheie):
    pereche = note.din_cheie(cheie)
    if pereche is None:
        return _negasit(request)
    utilizator = User.objects.filter(pk=pereche[0]).first()
    instrument = Instrument.objects.filter(pk=pereche[1]).select_related("category").first()
    if utilizator is None or instrument is None:
        return _negasit(request)

    existenta = Nota.objects.filter(utilizator=utilizator, instrument=instrument).first()
    text = request.POST.get("nota") if request.method == "POST" else request.GET.get("nota")
    valoare = note.valoare_nota(text)
    eroare = None
    if text is not None and valoare is None:
        # the lab: the parameter is checked, a whole number from 1 to 5
        eroare = _("“%(text)s” isn't a rating. A rating is a whole number of stars, from 1 to 5: choose one below.") % {"text": text[:20]}

    if request.method == "POST" and existenta is None and valoare is not None:
        if not note.cumparaturi(utilizator.pk, instrument.pk).exists():
            eroare = _("Only an instrument you bought, and didn't send back, can be rated from here.")
        else:
            try:
                with transaction.atomic():
                    existenta = Nota.objects.create(utilizator=utilizator, instrument=instrument, valoare=valoare)
            except IntegrityError:  # sent twice at once: the first one counts
                existenta = Nota.objects.get(utilizator=utilizator, instrument=instrument)
            else:
                messages.success(request, ngettext(
                    "Thank you! Your rating is saved: %(numar)s star.", "Thank you! Your rating is saved: %(numar)s stars.", valoare,
                ) % {"numar": valoare})
            return redirect(request.path)  # after a POST, a GET: reloading doesn't send it again

    return render(request, "instruments/nota.html", {
        "instrument": instrument,
        "utilizator": utilizator,
        "existenta": existenta,
        "aleasa": valoare,
        "eroare": eroare,
        "stele": range(1, 6),
    }, status=400 if eroare and request.method == "POST" else 200)
