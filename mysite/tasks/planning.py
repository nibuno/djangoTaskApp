from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from .forms import MilestoneForm, ProjectForm
from .models import Milestone, Project


def with_progress(queryset):
    return queryset.annotate(
        total=Count("tasks"), done=Count("tasks", filter=Q(tasks__status=2))
    )


@require_GET
def roadmap(request):
    projects = with_progress(Project.objects.all()).prefetch_related(
        Prefetch("milestones", queryset=with_progress(Milestone.objects.all()))
    )
    return render(request, "task/roadmap.html", {"projects": projects})


def edit_item(request, instance, form_class, label):
    form = form_class(
        request.POST if request.method == "POST" else None, instance=instance
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error("name", "同じ名前が既に使われています。")
        else:
            return redirect("roadmap")
    return render(
        request,
        "task/planning_form.html",
        {"form": form, "label": label, "item": instance, "planning_nav": True},
    )


@require_http_methods(["GET", "POST"])
def edit_project(request, pk=None):
    project = get_object_or_404(Project, pk=pk) if pk else Project()
    return edit_item(request, project, ProjectForm, "プロジェクト")


@require_http_methods(["GET", "POST"])
def edit_milestone(request, project_pk, pk=None):
    project = get_object_or_404(Project, pk=project_pk)
    milestone = (
        get_object_or_404(Milestone, project=project, pk=pk)
        if pk
        else Milestone(project=project)
    )
    return edit_item(request, milestone, MilestoneForm, "マイルストーン")
