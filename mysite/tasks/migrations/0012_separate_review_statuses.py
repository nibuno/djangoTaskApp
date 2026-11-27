from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0011_rename_review_status"),
    ]

    operations = [
        migrations.AlterField(
            model_name="task",
            name="status",
            field=models.IntegerField(
                choices=[
                    (0, "まだ"),
                    (1, "ぼちぼち"),
                    (4, "みてもらう"),
                    (3, "みなおし中"),
                    (2, "おわった"),
                ],
                default=0,
                verbose_name="ステータス",
            ),
        ),
        migrations.AlterField(
            model_name="taskcomment",
            name="new_status",
            field=models.IntegerField(
                blank=True,
                choices=[
                    (0, "まだ"),
                    (1, "ぼちぼち"),
                    (4, "みてもらう"),
                    (3, "みなおし中"),
                    (2, "おわった"),
                ],
                null=True,
                verbose_name="変更後のステータス",
            ),
        ),
        migrations.AlterField(
            model_name="taskcomment",
            name="previous_status",
            field=models.IntegerField(
                blank=True,
                choices=[
                    (0, "まだ"),
                    (1, "ぼちぼち"),
                    (4, "みてもらう"),
                    (3, "みなおし中"),
                    (2, "おわった"),
                ],
                null=True,
                verbose_name="変更前のステータス",
            ),
        ),
    ]
