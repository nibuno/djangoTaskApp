import json
import logging

from django.http import JsonResponse
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.views.generic.detail import DetailView
from django.views.generic.edit import CreateView, DeleteView, UpdateView
from django.views.generic.list import ListView

from .forms import TaskCreateForm, TaskEditForm, TaskSearchForm
from .models import Task
from .statuses import STATUS_CHOICES

logging.basicConfig(level=logging.INFO)


class TaskListView(ListView):
    model = Task
    template_name = "task/task_list.html"
    context_object_name = "tasks"

    def get_queryset(self):
        queryset = super().get_queryset()

        self.search_form = TaskSearchForm(self.request.GET)
        if not self.search_form.is_valid():
            return queryset.none()
        filters = self.search_form.cleaned_data
        title = filters["title"]
        content = filters["content"]
        statuses = filters["status"]
        limit_date = filters["limit_date"]
        if title:
            queryset = queryset.filter(title__icontains=title)
        if content:
            queryset = queryset.filter(content__icontains=content)
        if statuses:
            queryset = queryset.filter(status__in=statuses)
        if limit_date:
            queryset = queryset.filter(limit_date__lte=limit_date)

        return queryset.order_by("order", "pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        layout = "list" if params.get("view") == "list" else "board"
        params.pop("view", None)
        board_query = params.urlencode()
        params["view"] = "list"
        board_path = reverse("task_list")
        columns = {value: [] for value, _ in STATUS_CHOICES}
        for task in context["tasks"]:
            columns[task.status].append(task)
        context.update(
            search_form=self.search_form,
            layout=layout,
            board_url=f"{board_path}?{board_query}" if board_query else board_path,
            list_url=f"{board_path}?{params.urlencode()}",
            columns=[(value, label, columns[value]) for value, label in STATUS_CHOICES],
            filtered=any(self.request.GET.get(key) for key in self.search_form.fields),
            today=timezone.localdate(),
        )
        return context


class TaskCreateView(CreateView):
    model = Task
    form_class = TaskCreateForm
    template_name = "task/task_form.html"
    success_url = reverse_lazy("task_list")

    def get_initial(self):
        initial = super().get_initial()
        value = self.request.GET.get("status")
        if value in {str(status) for status, label in STATUS_CHOICES}:
            initial["status"] = int(value)
        return initial


class TaskDeleteView(DeleteView):
    http_method_names = ["post", "options"]
    model = Task
    success_url = reverse_lazy("task_list")


class TaskEditView(UpdateView):
    model = Task
    form_class = TaskEditForm
    template_name = "task/task_form.html"
    success_url = reverse_lazy("task_list")

    def form_valid(self, form):
        form.instance.updated_user = None
        return super().form_valid(form)


class TaskDetailView(DetailView):
    model = Task
    template_name = "task/task_detail.html"


@require_http_methods(["POST"])
def save_order(request) -> JsonResponse:
    """タスクの並び順を保存する

    並び順が同じ場合、何もしない
    並び順が異なる場合、新しい並び順を保存する

    タスクの数が多い場合、処理時間がかかる可能性が高い

    Args:
        request (HttpRequest): リクエスト
    return:
        JsonResponse: レスポンス
    """
    try:
        new_order = json.loads(request.body.decode("utf-8"))
        for idx, task_id in enumerate(new_order):
            task = Task.objects.get(pk=task_id)
            if task.order == idx:
                continue
            task.order = idx
            task.save()
            logging.info("task_id: %s, new_order: %s", task_id, idx)
        return JsonResponse({"status": "success", "new_order": new_order})
    except Exception as e:
        logging.exception("error")
        return JsonResponse({"status": "error", "message": str(e)})
