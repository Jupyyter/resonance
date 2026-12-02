"""Code that runs when something happens elsewhere, through Django's signals (connected in apps.py).

- after `migrate`: the staff's groups (grupuri.py);
- an account added to one of those groups becomes staff, so it can open the admin (lab 8);
- logging in or out takes away the "50% off" offer's permission (lab 8): the banner gives it for
  one visit only, so it's gone at log out, and also at the next login if the session just ran out.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

from .grupuri import GRUPURI_STAFF

OFERTA = ("instruments", "vizualizeaza_oferta")


def grup_nou_staff(sender, instance, action, reverse, pk_set, **kwargs):
    """m2m_changed on User.groups: added from the user's page (reverse=False: instance is the user)
    or from the group's side (reverse=True: instance is the group)."""
    if action != "post_add" or not pk_set:
        return
    User = get_user_model()
    if reverse:
        if instance.name in GRUPURI_STAFF:
            User.objects.filter(pk__in=pk_set, is_staff=False).update(is_staff=True)
    elif Group.objects.filter(pk__in=pk_set, name__in=GRUPURI_STAFF).exists() and not instance.is_staff:
        instance.is_staff = True
        instance.save(update_fields=["is_staff"])


def fara_oferta(sender, request, user, **kwargs):
    """user_logged_in and user_logged_out: the offer's permission goes. At log out, user is None
    if nobody was logged in."""
    if user is None or not user.pk:
        return
    permisiune = Permission.objects.filter(content_type__app_label=OFERTA[0], codename=OFERTA[1]).first()
    if permisiune is not None:
        user.user_permissions.remove(permisiune)
