from django.db import models

from .statuses import STATUS_CHOICES


class Project(models.Model):
    name = models.CharField("プロジェクト名", max_length=80, unique=True)

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self):
        return self.name


class Milestone(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="milestones"
    )
    name = models.CharField("マイルストーン名", max_length=80)
    due_date = models.DateField("予定日", null=True, blank=True)

    class Meta:
        ordering = [models.F("due_date").asc(nulls_last=True), "name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "name"], name="unique_project_milestone"
            )
        ]

    def __str__(self):
        return f"{self.project} / {self.name}"


class Task(models.Model):
    """タスクモデル"""

    class Priority(models.TextChoices):
        HIGH = "high", "高"
        NORMAL = "normal", "中"
        LOW = "low", "低"

    class Kind(models.TextChoices):
        TASK = "task", "タスク"
        BUG = "bug", "不具合"
        FEATURE = "feature", "機能要望"

    priority = models.CharField(
        "優先度", max_length=8, choices=Priority.choices, default=Priority.NORMAL
    )
    kind = models.CharField(
        "種別", max_length=8, choices=Kind.choices, default=Kind.TASK
    )
    assignee = models.CharField("担当者", max_length=80, blank=True)
    project = models.ForeignKey(
        Project,
        verbose_name="プロジェクト",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    milestone = models.ForeignKey(
        Milestone,
        verbose_name="マイルストーン",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    parent = models.ForeignKey(
        "self",
        verbose_name="親タスク",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
    )
    related_tasks = models.ManyToManyField(
        "self", verbose_name="関連タスク", blank=True
    )
    estimate_minutes = models.PositiveIntegerField(
        "見積時間（分）", null=True, blank=True
    )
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


class WorkLog(models.Model):
    task = models.ForeignKey(Task, related_name="work_logs", on_delete=models.CASCADE)
    day = models.DateField("作業日")
    minutes = models.PositiveIntegerField("作業時間（分）")
    note = models.CharField("作業内容", max_length=200, blank=True)
    entry_key = models.UUIDField(editable=False)

    class Meta:
        ordering = ["-day", "-pk"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(minutes__gt=0), name="positive_work_minutes"
            ),
            models.UniqueConstraint(
                fields=["task", "entry_key"], name="unique_task_work_entry"
            ),
        ]


class Attachment(models.Model):
    task = models.ForeignKey(Task, related_name="attachments", on_delete=models.CASCADE)
    filename = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    content = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
