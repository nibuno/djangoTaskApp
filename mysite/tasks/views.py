from django.views.generic.list import ListView
from django.views.generic.detail import DetailView
from django.views.generic.edit import CreateView, DeleteView, UpdateView, View
from django.urls import reverse_lazy
from .models import Task
from .forms import TaskSearchForm, TaskCreateForm, TaskEditForm
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
import json

import logging

logging.basicConfig(level=logging.INFO)


class TaskListView(ListView):
    model = Task
    template_name = "task/task_list.html"
    context_object_name = "tasks"

    def get_queryset(self):
        queryset = super().get_queryset()

        # 初期表示時は何をすべきか表示したいので未着手、進行中のタスクを表示する
        if not self.request.GET:
            queryset = queryset.filter(status__in=[0, 1]).order_by("order")
            return queryset

        title = self.request.GET.get("title")
        content = self.request.GET.get("content")
        statuses = self.request.GET.getlist("status")
        limit_date = self.request.GET.get("limit_date")

        # FIXME: title, contentを1つの検索フォームで検索できるようにする
        if title:
            queryset = queryset.filter(title__icontains=title)
        if content:
            queryset = queryset.filter(content__icontains=content)
        if statuses:
            queryset = queryset.filter(status__in=statuses)
        if limit_date:
            queryset = queryset.filter(limit_date__lte=limit_date)

        queryset = queryset.order_by("order")

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_form"] = TaskSearchForm(self.request.GET or None)
        return context


class TaskCreateView(CreateView):
    model = Task
    form_class = TaskCreateForm
    template_name = "task/task_create.html"
    success_url = reverse_lazy("task_list")


class TaskDeleteView(DeleteView):
    http_method_names = ["post", "options"]
    model = Task
    success_url = reverse_lazy("task_list")


class TaskEditView(UpdateView):
    model = Task
    form_class = TaskEditForm
    template_name = "task/task_edit.html"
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
