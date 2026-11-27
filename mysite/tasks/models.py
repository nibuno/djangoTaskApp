from django.db import models

from .statuses import STATUS_CHOICES


class Task(models.Model):
    """タスクモデル"""

    title = models.CharField("タイトル", max_length=100)
    content = models.TextField("本文", blank=True)
    status = models.IntegerField(
        verbose_name="ステータス", choices=STATUS_CHOICES, default=0
    )
    order = models.IntegerField(verbose_name="並び順", default=0)
    created_user = models.ForeignKey(
        to="auth.User",
        on_delete=models.PROTECT,
        related_name="created_user",
        null=True,
        blank=True,
    )
    limit_date = models.DateField(verbose_name="期限", blank=True, null=True)
    updated_user = models.ForeignKey(
        to="auth.User",
        on_delete=models.PROTECT,
        related_name="updated_user",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(verbose_name="投稿日", auto_now_add=True)
    updated_at = models.DateTimeField(verbose_name="更新日", auto_now=True)

    class Meta:
        db_table = "task"

    def __str__(self):
        return self.title


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    body = models.TextField("コメント")
    previous_status = models.IntegerField(
        "変更前のステータス", choices=STATUS_CHOICES, null=True, blank=True
    )
    new_status = models.IntegerField(
        "変更後のステータス", choices=STATUS_CHOICES, null=True, blank=True
    )
    created_at = models.DateTimeField("投稿日時", auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
