"""Every order has a number now (0021), so the column can ask for it: unique, never empty."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("instruments", "0021_numere_si_texte_in_romana")]
    operations = [
        migrations.AlterField(
            model_name="order",
            name="numar",
            field=models.CharField(editable=False, max_length=20, unique=True, verbose_name="order number"),
        ),
    ]
