import uuid

from django import forms
from django.db.models import Case, F, Q, Value, When
from django.utils import timezone

from .models import Milestone, Project, Task, WorkLog
from .statuses import STATUS_CHOICES


class TaskCommentForm(forms.Form):
    body = forms.CharField(
        label="コメントを書く",
        widget=forms.Textarea(attrs={"rows": 3}),
        error_messages={"required": "コメントを入力してください。"},
    )
    status = forms.TypedChoiceField(
        label="投稿時のステータス",
        choices=(("", "変更しない"), *STATUS_CHOICES),
        required=False,
        coerce=int,
        empty_value=None,
        error_messages={"invalid_choice": "ステータスを選び直してください。"},
    )


def parse_ticket_number(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    try:
        number = int(value)
    except ValueError:
        return None
    return number if 0 < number < 2**63 else None


def date_input():
    return forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})


class TaskSearchForm(forms.Form):
    title = forms.CharField(label="タイトル", required=False)
    content = forms.CharField(label="本文", required=False)
    status = forms.MultipleChoiceField(
        label="ステータス",
        choices=STATUS_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    limit_date = forms.DateField(label="期限", required=False, widget=date_input())
    project = forms.ModelChoiceField(
        label="プロジェクト",
        queryset=Project.objects.all(),
        required=False,
        empty_label="すべて",
    )
    milestone = forms.ModelChoiceField(
        label="マイルストーン",
        empty_label="すべて",
        queryset=Milestone.objects.select_related("project"),
        required=False,
    )
    assignee = forms.CharField(label="担当者", required=False, max_length=80)
    unassigned = forms.BooleanField(label="担当者が未定", required=False)
    overdue = forms.BooleanField(label="期限を過ぎた未完了タスク", required=False)
    priority = forms.ChoiceField(
        label="優先度", choices=[("", "すべて"), *Task.Priority.choices], required=False
    )
    kind = forms.ChoiceField(
        label="種別", choices=[("", "すべて"), *Task.Kind.choices], required=False
    )

    sort = forms.ChoiceField(
        label="並び順",
        choices=[
            ("", "手動順"),
            ("due", "期限が近い順"),
            ("priority", "優先度が高い順"),
            ("updated", "最近更新した順"),
        ],
        required=False,
    )

    def matches(self, *, list_layout=False):
        tasks = Task.objects.select_related("project", "milestone").order_by(
            "order", "pk"
        )
        if not self.is_valid():
            return tasks.none()
        data = self.cleaned_data
        title = data["title"]
        if title:
            query = Q(title__icontains=title)
            if title.startswith("#"):
                number = parse_ticket_number(title[1:])
                if number is not None:
                    query |= Q(pk=number)
            tasks = tasks.filter(query)
        for field in ("kind", "priority", "milestone", "project"):
            if data[field]:
                tasks = tasks.filter(**{field: data[field]})
        if data["content"]:
            tasks = tasks.filter(content__icontains=data["content"])
        if data["assignee"]:
            tasks = tasks.filter(assignee__icontains=data["assignee"])
        if data["unassigned"]:
            tasks = tasks.filter(assignee="")
        if data["status"]:
            tasks = tasks.filter(status__in=data["status"])
        if data["limit_date"]:
            tasks = tasks.filter(limit_date__lte=data["limit_date"])
        if data["overdue"]:
            tasks = tasks.exclude(status=2).filter(limit_date__lt=timezone.localdate())
        if list_layout:
            if data["sort"] == "due":
                return tasks.order_by(
                    F("limit_date").asc(nulls_last=True), "order", "pk"
                )
            if data["sort"] == "priority":
                rank = Case(
                    When(priority=Task.Priority.HIGH, then=Value(0)),
                    When(priority=Task.Priority.NORMAL, then=Value(1)),
                    default=Value(2),
                )
                return tasks.order_by(rank, "order", "pk")
            if data["sort"] == "updated":
                return tasks.order_by("-updated_at", "pk")
        return tasks


class ProjectOption(forms.Select):
    def create_option(self, *args, **kwargs):
        option = super().create_option(*args, **kwargs)
        instance = getattr(option["value"], "instance", None)
        if instance is not None:
            option["attrs"]["data-project"] = instance.project_id or ""
        return option


class ParentField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"#{obj.pk} {obj.title}"


class TaskCreateForm(forms.ModelForm):
    parent = ParentField(
        label="親タスク",
        queryset=Task.objects.filter(parent=None).order_by("pk"),
        required=False,
        widget=ProjectOption,
    )

    class Meta:
        model = Task
        fields = [
            "title",
            "content",
            "status",
            "limit_date",
            "kind",
            "priority",
            "assignee",
            "project",
            "milestone",
            "parent",
            "estimate_minutes",
        ]
        widgets = {"limit_date": date_input(), "milestone": ProjectOption}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("project", "milestone", "parent"):
            self.fields[name].empty_label = "未設定"
        self.fields["milestone"].queryset = Milestone.objects.select_related("project")
        if self.instance.pk:
            self.fields["parent"].queryset = self.fields["parent"].queryset.exclude(
                pk=self.instance.pk
            )
        # Older clients submit just the original four fields. A missing value
        # preserves metadata on edit, while an explicit empty value clears it.
        if self.is_bound:
            self.data = self.data.copy()
            for field in self.Meta.fields[4:]:
                if field not in self.data:
                    self.data[field] = self.initial.get(
                        field, self.fields[field].initial
                    )

    def clean(self):
        data = super().clean()
        project = data.get("project")
        parent = data.get("parent")
        milestone = data.get("milestone")
        if milestone and milestone.project_id != getattr(project, "pk", None):
            self.add_error(
                "milestone", "同じプロジェクトのマイルストーンを選んでください。"
            )
        if parent and parent.project_id != getattr(project, "pk", None):
            self.add_error("parent", "同じプロジェクトの親タスクを選んでください。")
        if (
            self.instance.pk
            and (parent or self.instance.project != project)
            and self.instance.children.exists()
        ):
            self.add_error(
                None,
                "子タスクがある間は、親タスクの設定やプロジェクトの移動はできません。",
            )
        return data


class TaskEditForm(TaskCreateForm):
    revision = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["revision"] = self.instance.updated_at.isoformat()

    def clean_revision(self):
        value = self.cleaned_data["revision"]
        if value and value != self.initial["revision"]:
            raise forms.ValidationError(
                "別の操作で更新されました。再読み込みして変更内容を確認してください。"
            )
        return value


class BulkForm(forms.Form):
    tasks = forms.ModelMultipleChoiceField(
        label="対象タスク", queryset=Task.objects.all(), required=True
    )
    status = forms.TypedChoiceField(
        label="ステータス",
        choices=[("", "変更しない"), *STATUS_CHOICES],
        required=False,
        coerce=int,
        empty_value=None,
    )
    priority = forms.ChoiceField(
        label="優先度",
        choices=[("", "変更しない"), *Task.Priority.choices],
        required=False,
    )
    assignee = forms.CharField(label="担当者", max_length=80, required=False)
    unassign = forms.BooleanField(label="担当者を外す", required=False)

    def clean(self):
        data = super().clean()
        if data.get("unassign") and data.get("assignee"):
            raise forms.ValidationError("担当者の指定と解除は同時にできません。")
        if data.get("status") is None and not any(
            data.get(key) for key in ("priority", "assignee", "unassign")
        ):
            raise forms.ValidationError("変更する項目を指定してください。")
        return data


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["name"]


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ["name", "due_date"]
        widgets = {"due_date": date_input()}

    def clean_name(self):
        name = self.cleaned_data["name"]
        if (
            Milestone.objects.filter(project=self.instance.project, name=name)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError("同じ名前のマイルストーンがあります。")
        return name


class RelatedTaskForm(forms.Form):
    target = forms.IntegerField(
        label="関連タスク番号", min_value=1, max_value=2**63 - 1
    )


class WorkLogForm(forms.ModelForm):
    token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)

    class Meta:
        model = WorkLog
        fields = ["day", "minutes", "note"]
        widgets = {"day": date_input(), "minutes": forms.NumberInput(attrs={"min": 1})}

    def clean_minutes(self):
        minutes = self.cleaned_data["minutes"]
        if minutes < 1:
            raise forms.ValidationError("1分以上を入力してください。")
        return minutes


class AttachmentForm(forms.Form):
    file = forms.FileField(label="ファイル", max_length=255)

    def clean_file(self):
        file = self.cleaned_data["file"]
        if any(ord(char) < 32 or ord(char) == 127 for char in file.name):
            raise forms.ValidationError("ファイル名に制御文字は使えません。")
        if file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("5 MiB以下のファイルを選んでください。")
        return file
