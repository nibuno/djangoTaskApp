from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0009_add_comment_status_change"),
    ]

    operations = [
        migrations.AlterField(
            model_name="task",
            name="status",
            field=models.IntegerField(
                choices=[
                    (0, "まだ"),
                    (1, "ぼちぼち"),
                    (3, "みてもらう"),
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
                    (3, "みてもらう"),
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
                    (3, "みてもらう"),
                    (2, "おわった"),
                ],
                null=True,
                verbose_name="変更前のステータス",
            ),
        ),
    ]
