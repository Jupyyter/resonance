"""Lab 11, task 8: the sample categories' names and descriptions in Romanian, for a database that
already has them (a new one gets them from date_exemplu/date.json, with incarca_date). Only the
ones still empty are filled in, so a translation changed in the admin stays."""
from django.db import migrations

ROMANA = {
    "Electric guitars": ("Chitări electrice", "Chitări cu corp plin sau semiacustice, cântate printr-un amplificator."),
    "Acoustic guitars": ("Chitări acustice", "Chitări cu corzi metalice și chitări clasice, care sună fără amplificator."),
    "Basses": ("Chitări bas", "Chitări bas electrice cu patru, cinci sau șase corzi."),
    "Keyboards and synthesizers": ("Clape și sintetizatoare", "Piane digitale, piane de scenă și sintetizatoare."),
    "Drums and percussion": ("Tobe și percuție", "Seturi de tobe acustice și electronice, cinele și percuție de mână."),
    "Studio and live gear": ("Echipament de studio și scenă", "Amplificatoare, interfețe audio și microfoane."),
}


def in_romana(apps, schema_editor):
    Category = apps.get_model("instruments", "Category")
    for categorie in Category.objects.filter(name__in=ROMANA):
        nume, descriere = ROMANA[categorie.name]
        categorie.name_ro = categorie.name_ro or nume
        categorie.description_ro = categorie.description_ro or descriere
        categorie.save(update_fields=["name_ro", "description_ro"])


class Migration(migrations.Migration):
    dependencies = [("instruments", "0018_lab11")]
    operations = [migrations.RunPython(in_romana, migrations.RunPython.noop)]
