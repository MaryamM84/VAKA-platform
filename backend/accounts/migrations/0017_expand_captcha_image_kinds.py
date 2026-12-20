# Expand the local image CAPTCHA category bank without changing existing rows.
from django.db import migrations, models
from django.db.models import Q


CAPTCHA_KINDS = [
    ("bike", "Bicycles"),
    ("light", "Traffic lights"),
    ("package", "Packages"),
    ("laptop", "Laptops"),
    ("van", "Delivery vans"),
]


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0016_captchaproof"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="captchachallenge",
            name="ck_captcha_image_kind",
        ),
        migrations.AlterField(
            model_name="captchachallenge",
            name="kind",
            field=models.CharField(max_length=8, choices=CAPTCHA_KINDS),
        ),
        migrations.AddConstraint(
            model_name="captchachallenge",
            constraint=models.CheckConstraint(
                condition=Q(
                    kind__in=["bike", "light", "package", "laptop", "van"]
                ),
                name="ck_captcha_image_kind",
            ),
        ),
    ]
