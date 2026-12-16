"""The columns for the two languages (docs/limbi.md) and the order's own number (RES-4831-7059).

- the Romanian twin of each text the pages show from the database, empty until it's filled in
  (0021 does it for the sample data);
- the language of each account's and each order's emails. Those that exist now keep English, the
  only language their emails have had;
- numar, the order's number, still empty here: 0021 gives one to every order, and only then 0022
  makes the column unique and required. Three migrations, because PostgreSQL won't change a table's
  rules in the same transaction as rows it has just updated.
"""
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("instruments", "0019_categorii_in_romana"),
    ]

    operations = [
        migrations.AddField(
            model_name="instrument",
            name="description_ro",
            field=models.TextField(
                blank=True,
                db_default="",
                default="",
                help_text="Shown on the pages in Romanian. Empty: the English description.",
                verbose_name="description in Romanian",
            ),
        ),
        migrations.AddField(
            model_name="recording",
            name="title_ro",
            field=models.CharField(blank=True, default="", max_length=80, verbose_name="title in Romanian"),
        ),
        migrations.AddField(
            model_name="service",
            name="name_ro",
            field=models.CharField(blank=True, default="", max_length=60, verbose_name="name in Romanian"),
        ),
        migrations.AddField(
            model_name="service",
            name="description_ro",
            field=models.TextField(blank=True, default="", verbose_name="description in Romanian"),
        ),
        migrations.AddField(
            model_name="department",
            name="name_ro",
            field=models.CharField(blank=True, default="", max_length=60, verbose_name="name in Romanian"),
        ),
        migrations.AddField(
            model_name="messagetype",
            name="name_ro",
            field=models.CharField(blank=True, default="", max_length=40, verbose_name="name in Romanian"),
        ),
        migrations.AddField(
            model_name="promotie",
            name="nume_ro",
            field=models.CharField(blank=True, default="", max_length=100, verbose_name="name in Romanian"),
        ),
        migrations.AddField(
            model_name="promotie",
            name="subiect_ro",
            field=models.CharField(blank=True, default="", max_length=150, verbose_name="email subject in Romanian"),
        ),
        migrations.AddField(
            model_name="promotie",
            name="mesaj_ro",
            field=models.TextField(blank=True, default="", max_length=2000, verbose_name="message in Romanian"),
        ),
        migrations.AddField(
            model_name="user",
            name="limba",
            field=models.CharField(
                choices=settings.LANGUAGES,
                db_default="en",
                default="en",
                help_text="The language of the emails it gets: the last one chosen in the site's footer.",
                max_length=2,
                verbose_name="language",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="limba",
            field=models.CharField(
                choices=settings.LANGUAGES, db_default="en", default="en", max_length=2, verbose_name="language"
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="numar",
            field=models.CharField(editable=False, max_length=20, null=True, verbose_name="order number"),
        ),
    ]
