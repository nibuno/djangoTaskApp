from urllib.parse import urlencode

from django.urls import reverse


def board_url(request):
    query = request.GET.get("board")
    return reverse("task_list") + ("?" + query if query else "")


def board_suffix(request):
    query = request.GET.get("board")
    return "?" + urlencode({"board": query}) if query else ""


def detail_url(request, pk):
    return reverse("task_detail", args=[pk]) + board_suffix(request)


def board_navigation(request):
    return {"back_to_tasks": board_url(request), "board_suffix": board_suffix(request)}
