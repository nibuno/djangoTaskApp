from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET, require_POST

from .forms import AttachmentForm
from .models import Attachment, Task
from .views import TaskDetailView


class UploadAttachmentView(TaskDetailView):
    http_method_names = ["post"]

    @transaction.atomic
    def post(self, request, pk):
        self.object = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        form = AttachmentForm(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_to_response(
                self.get_context_data(attachment_form=form), status=400
            )
        upload = form.cleaned_data["file"]
        self.object.attachments.create(
            filename=upload.name, size=upload.size, content=upload.read()
        )
        return redirect(reverse("task_detail", args=[pk]) + "#attachments")


@require_GET
def download(request, pk, file_pk):
    file = get_object_or_404(Attachment, pk=file_pk, task_id=pk)
    response = HttpResponse(
        bytes(file.content), content_type="application/octet-stream"
    )
    response["Content-Disposition"] = content_disposition_header(True, file.filename)
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_POST
def remove(request, pk, file_pk):
    file = get_object_or_404(Attachment.objects.only("pk"), pk=file_pk, task_id=pk)
    file.delete()
    return redirect(reverse("task_detail", args=[pk]) + "#attachments")
