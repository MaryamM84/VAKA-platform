from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("tasks", "0007_task_urgency"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SavedTask",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("task", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="saved_by", to="tasks.task")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="saved_tasks", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "saved_tasks",
                "constraints": [models.UniqueConstraint(fields=("user", "task"), name="uq_saved_task_user_task")],
                "indexes": [models.Index(fields=["user", "-created_at"], name="saved_task_user_time_idx")],
            },
        ),
    ]
