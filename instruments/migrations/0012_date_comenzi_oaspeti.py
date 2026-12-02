"""Fills in the new order columns for the orders that already exist, and gives every account with
an address a first saved address. A separate migration, between adding the columns (0011) and
making them unique and required (0013): PostgreSQL won't change a table's rules in the same
transaction as rows it has just updated.

Every order before this one was placed by an account, so the details come from its user.
"""
import uuid

from django.db import migrations


def completeaza(apps, schema_editor):
    Order = apps.get_model("instruments", "Order")
    Address = apps.get_model("instruments", "Address")
    User = apps.get_model("instruments", "User")

    for comanda in Order.objects.select_related("user"):
        utilizator = comanda.user
        comanda.cod = uuid.uuid4()  # each its own: a default would give them all the same one
        comanda.email = utilizator.email
        comanda.full_name = f"{utilizator.first_name} {utilizator.last_name}".strip() or utilizator.username
        comanda.phone = utilizator.phone
        if comanda.by_courier:
            comanda.delivery_city = utilizator.city
            comanda.delivery_county = utilizator.county
            if not comanda.delivery_address:
                # an order typed into the admin with no address: the account's, as the courier would use
                oras = ", ".join(x for x in (utilizator.city, utilizator.county) if x)
                linii = (comanda.full_name, utilizator.street, oras, utilizator.country, utilizator.phone)
                comanda.delivery_address = "\n".join(x for x in linii if x) or "(no address was recorded)"
        if comanda.status == "paid":  # the old "paid" meant "confirmed, in the workshop"
            comanda.status = "processing"
        if comanda.status != "placed":
            comanda.confirmed_at = comanda.placed_at
            if comanda.stripe_session and comanda.status != "cancelled":
                comanda.paid_at = comanda.placed_at
        comanda.save()

    for utilizator in User.objects.exclude(street="").exclude(city=""):
        if not Address.objects.filter(user=utilizator).exists():
            Address.objects.create(
                user=utilizator,
                label="Home",
                full_name=f"{utilizator.first_name} {utilizator.last_name}".strip() or utilizator.username,
                phone=utilizator.phone,
                street=utilizator.street,
                city=utilizator.city,
                county=utilizator.county,
                is_default=True,
            )


def inapoi(apps, schema_editor):
    Order = apps.get_model("instruments", "Order")
    Order.objects.filter(status="processing").update(status="paid")


class Migration(migrations.Migration):
    dependencies = [
        ("instruments", "0011_comenzi_oaspeti_livrare"),
    ]

    operations = [
        migrations.RunPython(completeaza, inapoi),
    ]
