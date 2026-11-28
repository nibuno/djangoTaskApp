from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .forms import WorkLogForm
from .models import Task, WorkLog


@require_http_methods(["GET", "POST"])
@transaction.atomic
def edit_work_log(request, pk, log_pk=None):
    tasks = (
        Task.objects.select_for_update()
        if request.method == "POST"
        else Task.objects.all()
    )
    task = get_object_or_404(tasks, pk=pk)
    log = (
        get_object_or_404(WorkLog, pk=log_pk, task=task)
        if log_pk
        else WorkLog(task=task)
    )
    initial = {"token": log.entry_key} if log_pk else {"day": timezone.localdate()}
    form = WorkLogForm(
        request.POST if request.method == "POST" else None,
        instance=log,
        initial=initial,
    )
    if request.method == "POST" and form.is_valid():
        if not log_pk:
            # Repeated submission of this form must not count the time twice.
            WorkLog.objects.get_or_create(
                task=task,
                entry_key=form.cleaned_data["token"],
                defaults={key: form.cleaned_data[key] for key in form.Meta.fields},
            )
        else:
            form.save()
        return redirect(reverse("task_detail", args=[pk]) + "#work-logs")
    return render(
        request, "task/work_log_form.html", {"task": task, "form": form, "log": log}
    )


@require_http_methods(["POST"])
@transaction.atomic
def delete_work_log(request, pk, log_pk):
    task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
    log = get_object_or_404(WorkLog, pk=log_pk, task=task)
    log.delete()
    return redirect(reverse("task_detail", args=[pk]) + "#work-logs")
