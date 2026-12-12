import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="AlertEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ts", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("rule", models.CharField(max_length=64)),
                ("severity", models.CharField(max_length=8)),
                ("kind", models.CharField(max_length=10)),
                ("message", models.CharField(max_length=300)),
                ("via", models.CharField(max_length=10)),
            ],
        ),
        migrations.CreateModel(
            name="AlertState",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("rule", models.CharField(max_length=64)),
                ("key", models.CharField(blank=True, default="", max_length=64)),
                ("severity", models.CharField(max_length=8)),
                ("state", models.CharField(default="ok", max_length=8)),
                ("message", models.CharField(blank=True, max_length=300)),
                ("first_fired_at", models.DateTimeField(null=True)),
                ("last_sent_at", models.DateTimeField(null=True)),
            ],
        ),
        migrations.CreateModel(
            name="Heartbeat",
            fields=[
                ("component", models.CharField(max_length=32, primary_key=True, serialize=False)),
                ("last_seen", models.DateTimeField()),
            ],
        ),
        migrations.CreateModel(
            name="Metric",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ts", models.DateTimeField(default=django.utils.timezone.now)),
                ("name", models.CharField(max_length=64)),
                ("value", models.FloatField(default=1)),
                ("labels", models.JSONField(default=dict)),
            ],
        ),
        migrations.AddIndex(
            model_name="metric",
            index=models.Index(fields=["name", "ts"], name="monitoring_metric_name_ts"),
        ),
        migrations.AddConstraint(
            model_name="alertstate",
            constraint=models.UniqueConstraint(fields=("rule", "key"), name="alertstate_rule_key"),
        ),
    ]
