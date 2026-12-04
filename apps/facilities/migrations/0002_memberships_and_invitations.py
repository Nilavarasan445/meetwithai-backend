from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def copy_members(apps, schema_editor):
    """Move the old plain members list into Membership rows; owners become 'owner'."""
    Facility = apps.get_model("facilities", "Facility")
    Membership = apps.get_model("facilities", "Membership")
    for facility in Facility.objects.all():
        Membership.objects.get_or_create(
            facility=facility, user_id=facility.owner_id, defaults={"role": "owner"}
        )
        for user in facility.members.all():
            if user.pk != facility.owner_id:
                Membership.objects.get_or_create(
                    facility=facility, user=user, defaults={"role": "member"}
                )


class Migration(migrations.Migration):

    dependencies = [
        ("facilities", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Membership",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("owner", "Owner"), ("admin", "Admin"), ("member", "Member")], default="member", max_length=10)),
                ("joined_at", models.DateTimeField(auto_now_add=True)),
                ("facility", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="facilities.facility")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "facility_memberships", "ordering": ["joined_at"]},
        ),
        migrations.AddConstraint(
            model_name="membership",
            constraint=models.UniqueConstraint(fields=("facility", "user"), name="unique_facility_member"),
        ),
        migrations.RunPython(copy_members, migrations.RunPython.noop),
        migrations.RemoveField(model_name="facility", name="members"),
        migrations.AddField(
            model_name="facility",
            name="members",
            field=models.ManyToManyField(blank=True, related_name="facilities", through="facilities.Membership", to=settings.AUTH_USER_MODEL),
        ),
        migrations.CreateModel(
            name="Invitation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254)),
                ("role", models.CharField(choices=[("owner", "Owner"), ("admin", "Admin"), ("member", "Member")], default="member", max_length=10)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("facility", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="invitations", to="facilities.facility")),
                ("invited_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "facility_invitations", "ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(
            model_name="invitation",
            constraint=models.UniqueConstraint(fields=("facility", "email"), name="unique_facility_invite"),
        ),
    ]
