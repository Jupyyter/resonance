"""Lab 8: the staff's groups, what each may do, and the checks the pages use.

The groups are made, and brought up to date, after every `python manage.py migrate` (the
post_migrate signal, connected in apps.py): a new database has them, and Administratori_site
gets the permissions of models added later. They can also be changed in the admin, under Groups.

- Administratori_produse: everything about the instruments (add, change, delete, view).
- Administratori_site: every permission there is. Only they open /info and /log.
- Moderatori: see the users, change their names and email, block and unblock them (admin.py
  keeps every other field read-only for them).

Being in one of them also makes the account staff, so it can log in to the admin: a group can't
give that, it's a flag on the account (semnale.py sets it).
"""
from django.contrib.auth.models import Group, Permission

PRODUSE = "Administratori_produse"
SITE = "Administratori_site"
MODERATORI = "Moderatori"
GRUPURI_STAFF = (PRODUSE, SITE, MODERATORI)

PERMISIUNI_MODERATORI = ["view_user", "change_user", "blocheaza_utilizatori"]


def actualizeaza_grupuri(**kwargs):
    """Makes the three groups if they're missing, and gives each its permissions. Run after every
    app's migrations; it only adds, so a permission given by hand in the admin stays."""
    produse, _ = Group.objects.get_or_create(name=PRODUSE)
    produse.permissions.add(*Permission.objects.filter(content_type__app_label="instruments", content_type__model="instrument"))
    site, _ = Group.objects.get_or_create(name=SITE)
    site.permissions.add(*Permission.objects.all())
    moderatori, _ = Group.objects.get_or_create(name=MODERATORI)
    moderatori.permissions.add(
        *Permission.objects.filter(content_type__app_label="instruments", codename__in=PERMISIUNI_MODERATORI)
    )


def in_grup(utilizator, nume):
    """True if the account is in that group. user.groups is read once per request and kept."""
    if not utilizator.is_authenticated:
        return False
    if not hasattr(utilizator, "_grupuri"):
        utilizator._grupuri = set(utilizator.groups.values_list("name", flat=True))
    return nume in utilizator._grupuri


def administreaza_site(utilizator):
    """Only Administratori_site may open /info, /log and a visit's page (lab 8)."""
    return in_grup(utilizator, SITE)


def e_moderator(utilizator):
    """A moderator and nothing more: the admin limits what they can change. A superuser or a site
    administrator in the group too keeps all their rights."""
    return (
        in_grup(utilizator, MODERATORI)
        and not utilizator.is_superuser
        and not in_grup(utilizator, SITE)
    )
