import csv
import json
from copy import copy
from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.views.generic.detail import DetailView
from django.views.generic.edit import CreateView, DeleteView, UpdateView
from django.views.generic.list import ListView

from .forms import (
    AttachmentForm,
    BulkForm,
    RelatedTaskForm,
    parse_ticket_number,
    TaskCommentForm,
    TaskCreateForm,
    TaskEditForm,
    TaskSearchForm,
)
from .models import Task, TaskComment
from .navigation import board_url, detail_url
from .history import record_edit
from .statuses import STATUS_CHOICES


class TaskListView(ListView):
    model = Task
    template_name = "task/task_list.html"
    context_object_name = "tasks"

    def get_queryset(self):
        self.search_form = TaskSearchForm(self.request.GET)
        return self.search_form.matches(
            list_layout=self.request.GET.get("view") == "list"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        layout = (
            "list" if params.get("view") == "list" or "bulk_form" in kwargs else "board"
        )
        params.pop("view", None)
        board_query = params.urlencode()
        params["view"] = "list"
        board_path = reverse("task_list")
        active_filters = []
        scope = {}
        if self.search_form.is_valid():
            for key, value in self.search_form.cleaned_data.items():
                if not value or (key == "sort" and layout != "list"):
                    continue
                field = self.search_form.fields[key]
                remaining = self.request.GET.copy()
                remaining.pop(key, None)
                query = remaining.urlencode()
                if key == "status":
                    text = "・".join(dict(STATUS_CHOICES)[int(item)] for item in value)
                elif key in {"kind", "priority", "sort"}:
                    text = dict(field.choices)[value]
                elif value is True:
                    text = ""
                else:
                    text = str(value)
                active_filters.append(
                    (
                        field.label,
                        text,
                        f"{board_path}?{query}" if query else board_path,
                    )
                )
            project = self.search_form.cleaned_data["project"]
            milestone = self.search_form.cleaned_data["milestone"]
            if milestone:
                scope.update(project=milestone.project_id, milestone=milestone.pk)
            elif project:
                scope["project"] = project.pk
        if self.request.GET:
            scope["board"] = self.request.GET.urlencode()
        create_url = reverse("task_create")
        if scope:
            create_url += "?" + urlencode(scope)
        columns = {value: [] for value, _ in STATUS_CHOICES}
        for task in context["tasks"]:
            columns[task.status].append(task)
        quick_filters = []
        for key, label in (("unassigned", "担当未定"), ("overdue", "期限超過")):
            query = self.request.GET.copy()
            active = bool(self.search_form.cleaned_data.get(key))
            if active:
                query.pop(key, None)
            else:
                query[key] = "on"
            quick_filters.append(
                (label, active, board_path + ("?" + query.urlencode() if query else ""))
            )
        context.update(
            create_url=create_url,
            create_query=urlencode(scope),
            search_form=self.search_form,
            bulk_form=kwargs.get("bulk_form", BulkForm(auto_id="bulk_%s")),
            active_filters=active_filters,
            quick_filters=quick_filters,
            statuses=STATUS_CHOICES,
            query_string=self.request.GET.urlencode(),
            layout=layout,
            board_url=f"{board_path}?{board_query}" if board_query else board_path,
            list_url=f"{board_path}?{params.urlencode()}",
            columns=[(value, label, columns[value]) for value, label in STATUS_CHOICES],
            filtered=any(self.request.GET.get(key) for key in self.search_form.fields),
            today=timezone.localdate(),
        )
        return context


def lock_edit_targets(request, pk=None):
    # A parent must stay a root in the same project until the child is saved.
    ids = {pk} if pk is not None else set()
    parent = parse_ticket_number(request.POST.get("parent", request.GET.get("parent")))
    if parent is not None:
        ids.add(parent)
    list(
        Task.objects.filter(pk__in=ids)
        .order_by("pk")
        .select_for_update()
        .values_list("pk", flat=True)
    )


class TaskCreateView(CreateView):
    model = Task
    form_class = TaskCreateForm
    template_name = "task/task_form.html"

    def get_success_url(self):
        return board_url(self.request)

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        lock_edit_targets(request)
        return super().post(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()
        value = self.request.GET.get("status")
        if value in {str(status) for status, label in STATUS_CHOICES}:
            initial["status"] = int(value)
        for field in ("project", "milestone", "parent"):
            number = parse_ticket_number(self.request.GET.get(field))
            if number is not None:
                initial[field] = number
        if "parent" in initial:
            parent = get_object_or_404(Task, pk=initial["parent"], parent=None)
            initial.update(project=parent.project_id, milestone=parent.milestone_id)
        return initial


class TaskDeleteView(DeleteView):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def get_queryset(self):
        return super().get_queryset().select_for_update()

    http_method_names = ["post", "options"]
    model = Task

    def get_success_url(self):
        return board_url(self.request)


class TaskEditView(UpdateView):
    model = Task
    form_class = TaskEditForm
    template_name = "task/task_form.html"

    def get_success_url(self):
        return board_url(self.request)

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        lock_edit_targets(request, kwargs["pk"])
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        previous = Task.objects.get(pk=self.object.pk)
        form.instance.updated_user = None
        response = super().form_valid(form)
        record_edit(form.instance, previous, form.Meta.fields)
        return response


class TaskDetailView(DetailView):
    model = Task
    template_name = "task/task_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["comments"] = self.object.comments.all()
        logs = list(self.object.work_logs.all())
        context.update(
            work_logs=logs,
            spent_minutes=sum(log.minutes for log in logs),
            related=self.object.related_tasks.order_by("pk"),
            attachments=self.object.attachments.defer("content"),
            attachment_form=kwargs.get("attachment_form", AttachmentForm()),
            relation_form=kwargs.get("relation_form", RelatedTaskForm()),
        )

        if "comment_form" not in context:
            context["comment_form"] = TaskCommentForm()
        return context

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        self.object = self.get_object(queryset=self.get_queryset().select_for_update())
        form = TaskCommentForm(request.POST)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(comment_form=form))
        comment = TaskComment(task=self.object, body=form.cleaned_data["body"])
        status = form.cleaned_data["status"]
        if status is not None and status != self.object.status:
            comment.previous_status = self.object.status
            comment.new_status = status
            self.object.status = status
            self.object.updated_user = None
            self.object.save(update_fields=["status", "updated_at", "updated_user"])
        comment.save()
        url = detail_url(request, self.object.pk)
        return redirect(f"{url}#comment-{comment.pk}")


@require_http_methods(["POST"])
@transaction.atomic
def move_task(request, pk):
    """指定されたカードの直前へ移動する。列の末尾では before を省略する。"""
    try:
        status = int(request.POST["status"]) if "status" in request.POST else None
        before = int(request.POST["before"]) if request.POST.get("before") else None
    except ValueError:
        return JsonResponse({"error": "移動先が正しくありません。"}, status=400)
    if status is not None and status not in dict(STATUS_CHOICES):
        return JsonResponse({"error": "ステータスが正しくありません。"}, status=400)

    # 表示されていないカードも含め、移動対象以外の相対順を保つ。
    locked = (
        Task.objects.select_for_update().only("pk", "order", "status").order_by("pk")
    )
    by_id = {task.pk: task for task in locked}
    task = by_id.get(pk)
    if task is None:
        return JsonResponse({"error": "対象のタスクがありません。"}, status=404)
    anchor = by_id.get(before)
    if before is not None and (
        not anchor or (status is not None and anchor.status != status)
    ):
        return JsonResponse({"error": "移動先が変更されています。"}, status=409)
    if before == pk:
        return JsonResponse({"status": "success"})

    others = (item for item in by_id.values() if item.pk != pk)
    ordered = sorted(others, key=lambda item: (item.order, item.pk))
    if anchor:
        position = ordered.index(anchor)
    elif status is None:
        position = len(ordered)
    else:
        lane_ends = (i + 1 for i, item in enumerate(ordered) if item.status == status)
        position = max(lane_ends, default=len(ordered))
    ordered.insert(position, task)
    if status is not None and task.status != status:
        previous = copy(task)
        task.status = status
        task.updated_user = None
        task.save(update_fields=["status", "updated_at", "updated_user"])
        record_edit(task, previous, ["status"])
    changed = []
    for index, item in enumerate(ordered):
        if item.order != index:
            item.order = index
            changed.append(item)
    if changed:
        Task.objects.bulk_update(changed, ["order"])
    return JsonResponse({"status": "success"})


@require_http_methods(["POST"])
def save_order(request) -> JsonResponse:
    try:
        submitted = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        submitted = None
    ids = (
        [parse_ticket_number(value) for value in submitted]
        if isinstance(submitted, list)
        else None
    )
    if ids is None or None in ids:
        return JsonResponse(
            {"status": "error", "message": "並び順が正しくありません。"}, status=400
        )
    with transaction.atomic():
        tasks = {
            task.pk: task
            for task in Task.objects.select_for_update()
            .filter(pk__in=ids)
            .order_by("pk")
        }
        if len(tasks) != len(ids):
            return JsonResponse(
                {"status": "error", "message": "対象を読み直してください。"}, status=409
            )
        changed = []
        for index, pk in enumerate(ids):
            if tasks[pk].order != index:
                tasks[pk].order = index
                changed.append(tasks[pk])
        Task.objects.bulk_update(changed, ["order"])
    return JsonResponse({"status": "success", "new_order": submitted})


class BulkUpdateView(TaskListView):
    http_method_names = ["post"]

    @transaction.atomic
    def post(self, request):
        self.object_list = self.get_queryset()
        form = BulkForm(request.POST, auto_id="bulk_%s")
        form.fields["tasks"].queryset = (
            self.object_list.select_related(None).select_for_update().order_by("pk")
        )
        if not form.is_valid():
            return self.render_to_response(
                self.get_context_data(bulk_form=form), status=400
            )
        data = form.cleaned_data
        changes = {}
        if data["status"] is not None:
            changes["status"] = data["status"]
        if data["priority"]:
            changes["priority"] = data["priority"]
        if data["assignee"] or data["unassign"]:
            changes["assignee"] = data["assignee"]
        count = 0
        for task in data["tasks"]:
            if all(getattr(task, key) == value for key, value in changes.items()):
                continue
            previous = copy(task)
            for field, value in changes.items():
                setattr(task, field, value)
            task.updated_user = None
            task.save(update_fields=[*changes, "updated_at", "updated_user"])
            record_edit(task, previous, changes)
            count += 1
        messages.success(request, f"{count}件のタスクを更新しました。")
        params = request.GET.copy()
        if request.POST.get("return_layout") == "board":
            params.pop("view", None)
            query = params.urlencode()
            target = reverse("task_list") + ("?" + query if query else "")
            return redirect(
                target
                + (f"#lane-{data['status']}" if data["status"] is not None else "")
            )
        params["view"] = "list"
        return redirect(f"{reverse('task_list')}?{params.urlencode()}")


@require_http_methods(["GET"])
def export_tasks(request):
    form = TaskSearchForm(request.GET)
    if not form.is_valid():
        return HttpResponse("検索条件を確認してください。", status=400)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="tasks.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(
        [
            "番号",
            "タイトル",
            "本文",
            "ステータス",
            "種別",
            "優先度",
            "担当者",
            "期限",
            "プロジェクト",
            "マイルストーン",
            "親タスク番号",
        ]
    )
    for task in form.matches(list_layout=request.GET.get("view") == "list").iterator():
        row = [
            task.pk,
            task.title,
            task.content,
            task.get_status_display(),
            task.get_kind_display(),
            task.get_priority_display(),
            task.assignee,
            task.limit_date,
            task.project,
            task.milestone.name if task.milestone_id else "",
            task.parent_id,
        ]
        # Spreadsheet applications may interpret cells starting with these characters as formulas.
        cells = [str(value) if value is not None else "" for value in row]
        writer.writerow(
            [
                "'" + cell
                if cell.lstrip().startswith(("=", "+", "-", "@"))
                or cell.startswith(("\t", "\r", "\n"))
                else cell
                for cell in cells
            ]
        )
    return response


class LinkTaskView(TaskDetailView):
    http_method_names = ["post"]

    @transaction.atomic
    def post(self, request, pk):
        form = RelatedTaskForm(request.POST)
        if form.is_valid():
            target_pk = form.cleaned_data["target"]
            locked = (
                Task.objects.select_for_update()
                .filter(pk__in=[pk, target_pk])
                .order_by("pk")
            )
            tasks = {task.pk: task for task in locked}
            if pk not in tasks:
                raise Http404
            if target_pk == pk:
                form.add_error("target", "別のタスク番号を指定してください。")
            elif target_pk not in tasks:
                form.add_error("target", "指定したタスクがありません。")
            else:
                tasks[pk].related_tasks.add(tasks[target_pk])
                return redirect(detail_url(request, pk) + "#relations")
        self.object = self.get_object()
        return self.render_to_response(
            self.get_context_data(relation_form=form), status=400
        )


@require_http_methods(["POST"])
@transaction.atomic
def unlink_task(request, pk, target_pk):
    locked = (
        Task.objects.select_for_update().filter(pk__in=[pk, target_pk]).order_by("pk")
    )
    tasks = {task.pk: task for task in locked}
    if pk not in tasks:
        raise Http404
    tasks[pk].related_tasks.remove(target_pk)
    return redirect(detail_url(request, pk) + "#relations")
