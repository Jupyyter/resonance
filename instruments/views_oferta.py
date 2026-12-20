"""Lab 8, task 3: the "50% off" banner and its offer page.

- The banner is on the home page, for logged-in accounts only (index.html), and the browser shows
  it three times in ten (oferta.js): the chance is decided by the page's script, not the server.
- Clicking it sends a small form here (POST /oferta/primeste): the account gets the permission
  instruments.vizualizeaza_oferta, and the offer page opens.
- Logging out takes the permission away again, and so does the next login (semnale.py), so the
  offer lasts for one visit.
- /oferta without the permission: the 403 page, titled, in Romanian, "Eroare afisare oferta".
"""
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Permission
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .interzis import raspuns_403
from .models import Service

PERMISIUNE = "instruments.vizualizeaza_oferta"


@login_required
@require_POST
def primeste_oferta(request):
    permisiune = Permission.objects.get(content_type__app_label="instruments", codename="vizualizeaza_oferta")
    request.user.user_permissions.add(permisiune)
    return redirect("instruments:oferta")


def oferta(request):
    if not request.user.has_perm(PERMISIUNE):
        # in Romanian, the lab's words: "Eroare afisare oferta", "Nu ai voie să vizualizezi oferta"
        return raspuns_403(request, _("Error showing the offer"), _("You aren't allowed to see the offer"))
    # the workshop's services, at half price: what the offer is for
    servicii = Service.objects.filter(available=True).order_by("price")
    return render(request, "instruments/oferta.html", {
        "servicii": [(s, s.price / 2) for s in servicii],
        "cod": f"JUMATATE-{request.user.pk:04d}",
    })
