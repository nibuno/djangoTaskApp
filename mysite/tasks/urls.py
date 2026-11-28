from django.urls import path
from . import attachments, planning, worklogs
from .views import (
    BulkUpdateView,
    LinkTaskView,
    unlink_task,
    export_tasks,
    TaskCreateView,
    TaskListView,
    TaskDeleteView,
    TaskEditView,
    TaskDetailView,
    save_order,
    move_task,
)

urlpatterns = [
    path("", TaskListView.as_view(), name="task_list"),
    path("roadmap/", planning.roadmap, name="roadmap"),
    path("projects/new/", planning.edit_project, name="project_create"),
    path("projects/<int:pk>/edit/", planning.edit_project, name="project_edit"),
    path(
        "projects/<int:project_pk>/milestones/new/",
        planning.edit_milestone,
        name="milestone_create",
    ),
    path(
        "projects/<int:project_pk>/milestones/<int:pk>/edit/",
        planning.edit_milestone,
        name="milestone_edit",
    ),
    path("bulk/", BulkUpdateView.as_view(), name="task_bulk"),
    path("<int:pk>/relations/", LinkTaskView.as_view(), name="task_link"),
    path("<int:pk>/relations/<int:target_pk>/remove/", unlink_task, name="task_unlink"),
    path("<int:pk>/work/new/", worklogs.edit_work_log, name="work_log_create"),
    path(
        "<int:pk>/work/<int:log_pk>/edit/", worklogs.edit_work_log, name="work_log_edit"
    ),
    path(
        "<int:pk>/work/<int:log_pk>/delete/",
        worklogs.delete_work_log,
        name="work_log_delete",
    ),
    path(
        "<int:pk>/files/",
        attachments.UploadAttachmentView.as_view(),
        name="attachment_upload",
    ),
    path(
        "<int:pk>/files/<int:file_pk>/",
        attachments.download,
        name="attachment_download",
    ),
    path(
        "<int:pk>/files/<int:file_pk>/remove/",
        attachments.remove,
        name="attachment_remove",
    ),
    path("export.csv", export_tasks, name="task_export"),
    path("create/", TaskCreateView.as_view(), name="task_create"),
    path("delete/<int:pk>", TaskDeleteView.as_view(), name="task_delete"),
    path("edit/<int:pk>", TaskEditView.as_view(), name="task_edit"),
    path("detail/<int:pk>", TaskDetailView.as_view(), name="task_detail"),
    path("save_order/", save_order, name="save_order"),
    path("<int:pk>/move/", move_task, name="task_move"),
]
