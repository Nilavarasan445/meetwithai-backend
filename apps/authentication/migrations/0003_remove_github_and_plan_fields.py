from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("authentication", "0002_user_github_fields"),
    ]

    operations = [
        migrations.RemoveField(model_name="user", name="github_access_token"),
        migrations.RemoveField(model_name="user", name="github_username"),
        migrations.RemoveField(model_name="user", name="plan"),
        migrations.RemoveField(model_name="user", name="meetings_this_month"),
    ]
