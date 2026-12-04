from django.db import migrations


def drop_meeting_column(apps, schema_editor):
    """Drop the old tasks.meeting_id column (meetings feature removed) if it still exists."""
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        columns = [
            col.name
            for col in connection.introspection.get_table_description(cursor, "tasks")
        ]
    if "meeting_id" not in columns:
        return
    if connection.vendor == "sqlite":
        # SQLite cannot drop an indexed FK column; rebuild the table from the
        # current model state, which no longer has the meeting field.
        schema_editor._remake_table(apps.get_model("tasks", "Task"))
    else:
        # PostgreSQL/MySQL drop the column's index and FK constraint with it.
        schema_editor.execute("ALTER TABLE tasks DROP COLUMN meeting_id")


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0003_task_estimated_minutes"),
    ]

    operations = [
        migrations.RunPython(drop_meeting_column, migrations.RunPython.noop),
    ]
