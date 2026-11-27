from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0008_add_task_comments"),
    ]

    operations = [
        migrations.AddField(
            model_name="taskcomment",
            name="new_status",
            field=models.IntegerField(
                blank=True,
                choices=[(0, "まだ"), (1, "ぼちぼち"), (2, "おわった")],
                null=True,
                verbose_name="変更後のステータス",
            ),
        ),
        migrations.AddField(
            model_name="taskcomment",
            name="previous_status",
            field=models.IntegerField(
                blank=True,
                choices=[(0, "まだ"), (1, "ぼちぼち"), (2, "おわった")],
                null=True,
                verbose_name="変更前のステータス",
            ),
        ),
    ]
