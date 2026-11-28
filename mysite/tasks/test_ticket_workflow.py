import csv
from datetime import date
from io import StringIO
from uuid import uuid4

import pytest
from django.urls import reverse
from freezegun import freeze_time

from .models import Milestone, Project, Task, WorkLog


pytestmark = pytest.mark.django_db


def test_project_planning_from_creation_through_completion(client):
    assert (
        client.post(reverse("project_create"), {"name": "業務改善"}).status_code == 302
    )
    project = Project.objects.get()
    url = reverse("milestone_create", args=[project.pk])
    milestone_data = {"name": "初回公開", "due_date": "2027-02-28"}
    assert client.post(url, milestone_data).status_code == 302
    assert "同じ名前" in client.post(url, milestone_data).content.decode()
    milestone = Milestone.objects.get()
    task_data = {
        "title": "申請画面を公開",
        "status": 0,
        "assignee": "青木",
        "priority": "high",
        "kind": "feature",
        "project": project.pk,
        "milestone": milestone.pk,
    }
    assert client.post(reverse("task_create"), task_data).status_code == 302
    task = Task.objects.get()
    child_form = client.get(reverse("task_create"), {"parent": task.pk}).context["form"]
    assert child_form.initial["project"] == project.pk
    assert child_form.initial["milestone"] == milestone.pk
    assert (
        client.post(
            reverse("task_create"),
            {**task_data, "title": "表示確認", "parent": task.pk},
        ).status_code
        == 302
    )
    child = task.children.get()
    client.post(
        reverse("task_detail", args=[child.pk]), {"body": "確認済み", "status": 2}
    )
    board = client.get(
        reverse("task_list"),
        {
            "project": project.pk,
            "milestone": milestone.pk,
            "priority": "high",
            "kind": "feature",
            "assignee": "青木",
            "status": [2],
        },
    )
    assert list(board.context["tasks"]) == [child]
    roadmap = client.get(reverse("roadmap"))
    assert roadmap.content.decode().count("完了 1 / 2 件") == 2
    edit_url = reverse("milestone_edit", args=[project.pk, milestone.pk])
    assert (
        client.post(edit_url, {"name": "正式公開", "due_date": ""}).status_code == 302
    )
    assert (
        "正式公開"
        in client.get(reverse("task_detail", args=[child.pk])).content.decode()
    )


def test_hierarchy_and_project_boundaries(client):
    project = Project.objects.create(name="A")
    other = Project.objects.create(name="B")
    parent = Task.objects.create(title="親", project=project)
    child = Task.objects.create(title="子", parent=parent, project=project)
    milestone = Milestone.objects.create(name="公開", project=other)
    data = {"title": "検証", "status": 0, "project": project.pk}
    create = reverse("task_create")
    assert (
        "milestone"
        in client.post(create, {**data, "milestone": milestone.pk})
        .context["form"]
        .errors
    )
    assert (
        "parent"
        in client.post(create, {**data, "project": other.pk, "parent": parent.pk})
        .context["form"]
        .errors
    )
    assert (
        "parent"
        in client.post(create, {**data, "parent": child.pk}).context["form"].errors
    )
    edit = reverse("task_edit", args=[parent.pk])
    for fields in ({"parent": parent.pk}, {"parent": child.pk}, {"project": other.pk}):
        assert client.post(edit, {**data, **fields}).context["form"].errors
    assert client.post(reverse("task_delete", args=[parent.pk])).status_code == 302
    child.refresh_from_db()
    assert child.parent_id is None and child.project_id == project.pk


def test_edit_compatibility_audit_and_stale_revision(client):
    task = Task.objects.create(
        title="準備", priority="high", assignee="青木", estimate_minutes=90
    )
    edit = reverse("task_edit", args=[task.pk])
    revision = client.get(edit).context["form"]["revision"].value()
    assert (
        client.post(
            edit, {"title": "準備完了", "status": 1, "revision": revision}
        ).status_code
        == 302
    )
    task.refresh_from_db()
    assert (task.assignee, task.priority, task.estimate_minutes) == ("青木", "high", 90)
    record = task.comments.get()
    assert (record.previous_status, record.new_status) == (0, 1)
    assert "準備 → 準備完了" in record.body
    stale = client.post(edit, {"title": "上書き", "status": 2, "revision": revision})
    assert "revision" in stale.context["form"].errors
    task.refresh_from_db()
    assert task.title == "準備完了"
    assert (
        client.post(reverse("task_move", args=[task.pk]), {"status": 4}).status_code
        == 200
    )
    assert task.comments.last().previous_status == 1


def test_bulk_update_is_atomic_filtered_and_repeatable(client):
    a = Task.objects.create(title="対応1", status=1)
    b = Task.objects.create(title="対応2", status=1)
    other = Task.objects.create(title="別件", status=1)
    url = reverse("task_bulk") + "?view=list&status=1"
    data = {"tasks": [a.pk, b.pk], "status": "0", "priority": "low", "assignee": "田中"}
    assert client.post(url, {**data, "tasks": [a.pk, 999999]}).status_code == 400
    assert client.post(url, {**data, "unassign": "on"}).status_code == 400
    assert client.post(url, {"tasks": [a.pk]}).status_code == 400
    assert Task.objects.filter(status=1).count() == 3
    response = client.post(url, data)
    assert response.status_code == 302
    assert list(client.get(response.url).context["tasks"]) == [other]
    for task in (a, b):
        task.refresh_from_db()
        assert (task.status, task.priority, task.assignee) == (0, "low", "田中")
        comment = task.comments.get()
        assert "担当者" in comment.body and (
            comment.previous_status,
            comment.new_status,
        ) == (1, 0)
    assert client.post(url, data).status_code == 400
    unfiltered = reverse("task_bulk") + "?view=list"
    assert client.post(unfiltered, data).status_code == 302
    assert a.comments.count() == 1
    assert (
        client.post(unfiltered, {"tasks": [a.pk], "unassign": "on"}).status_code == 302
    )
    a.refresh_from_db()
    assert a.assignee == ""


@freeze_time("2026-11-28 04:00:00+00:00")
def test_export_matches_filters_and_escapes_spreadsheet_formulas(client):
    task = Task.objects.create(
        title='=1+1,"例"', content="一行目\n二行目", limit_date=date(2026, 11, 27)
    )
    Task.objects.create(title="完了", status=2, limit_date=task.limit_date)
    Task.objects.create(title="本日期限", limit_date=date(2026, 11, 28))
    Task.objects.create(title="担当済み", limit_date=task.limit_date, assignee="青木")
    params = {"overdue": "on", "unassigned": "on"}
    assert list(client.get(reverse("task_list"), params).context["tasks"]) == [task]
    assert list(
        client.get(reverse("task_list"), {"title": f"#{task.pk}"}).context["tasks"]
    ) == [task]
    response = client.get(reverse("task_export"), params)
    rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 2
    assert rows[1][:3] == [str(task.pk), "'" + task.title, task.content]
    assert client.get(reverse("task_export"), {"status": 99}).status_code == 400


def test_related_tasks_are_symmetric_unique_and_removable(client):
    a = Task.objects.create(title="申請")
    b = Task.objects.create(title="受付")
    url = reverse("task_link", args=[a.pk])
    assert client.post(url, {"target": a.pk}).status_code == 400
    assert client.post(url, {"target": b.pk + 1}).status_code == 400
    for _ in range(2):
        assert client.post(url, {"target": b.pk}).status_code == 302
    assert list(b.related_tasks.all()) == [a]
    remove = reverse("task_unlink", args=[b.pk, a.pk])
    assert client.get(remove).status_code == 405
    assert client.post(remove).status_code == 302
    assert not a.related_tasks.exists() and not b.related_tasks.exists()


def test_time_entries_total_edit_retry_and_task_scope(client):
    task = Task.objects.create(title="調査", estimate_minutes=90)
    other = Task.objects.create(title="別件")
    url = reverse("work_log_create", args=[task.pk])
    token = client.get(url).context["form"]["token"].value()
    data = {"token": token, "day": "2026-11-28", "minutes": 45, "note": "調査"}
    assert client.post(url, {**data, "minutes": 0}).context["form"].errors
    for _ in range(2):
        assert client.post(url, data).status_code == 302
    log = WorkLog.objects.get()
    client.post(url, {**data, "minutes": 25, "token": uuid4()})
    assert (
        "実績 70 分 · 見積 90 分"
        in client.get(reverse("task_detail", args=[task.pk])).content.decode()
    )
    assert (
        client.post(
            reverse("work_log_edit", args=[task.pk, log.pk]), {**data, "minutes": 30}
        ).status_code
        == 302
    )
    assert (
        client.post(reverse("work_log_delete", args=[other.pk, log.pk])).status_code
        == 404
    )
    assert (
        client.post(reverse("work_log_delete", args=[task.pk, log.pk])).status_code
        == 302
    )
    assert task.work_logs.get().minutes == 25


@pytest.mark.django_db(transaction=True)
def test_existing_board_survives_schema_upgrade():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    old_schema = [("tasks", "0012_separate_review_statuses")]
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate(old_schema)
    try:
        old = executor.loader.project_state(old_schema).apps
        task = old.get_model("tasks", "Task").objects.create(
            title="引き継ぎ", status=4, order=7, limit_date=date(2026, 12, 1)
        )
        old.get_model("tasks", "TaskComment").objects.create(
            task=task, body="レビュー待ち"
        )
    finally:
        MigrationExecutor(connection).migrate(latest)
    actual = Task.objects.get(pk=task.pk)
    assert (actual.status, actual.order, actual.limit_date) == (4, 7, task.limit_date)
    assert (actual.priority, actual.kind, actual.assignee) == ("normal", "task", "")
    assert (
        actual.project_id is None
        and actual.parent_id is None
        and actual.milestone_id is None
    )
    assert actual.comments.get().body == "レビュー待ち"


def test_attachments_download_remove_and_size_limit(client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    task = Task.objects.create(title="資料確認")
    other = Task.objects.create(title="別件")
    upload = reverse("attachment_upload", args=[task.pk])
    payload = b"meeting notes"
    assert (
        client.post(
            upload, {"file": SimpleUploadedFile("検討メモ.txt", payload)}
        ).status_code
        == 302
    )
    file = task.attachments.get()
    download = reverse("attachment_download", args=[task.pk, file.pk])
    response = client.get(download)
    assert response.content == payload
    assert response["Content-Type"] == "application/octet-stream"
    assert response["Content-Disposition"].startswith("attachment;")
    assert (
        client.get(reverse("attachment_download", args=[other.pk, file.pk])).status_code
        == 404
    )
    assert (
        client.post(reverse("attachment_remove", args=[other.pk, file.pk])).status_code
        == 404
    )
    too_large = SimpleUploadedFile("large.bin", b"a" * (5 * 1024 * 1024 + 1))
    assert client.post(upload, {"file": too_large}).status_code == 400
    assert task.attachments.count() == 1
    assert (
        client.post(reverse("attachment_remove", args=[task.pk, file.pk])).status_code
        == 302
    )
    assert client.get(download).status_code == 404


def test_list_sort_and_csv_order_preserve_manual_board_order(client):
    first = Task.objects.create(
        title="先頭", priority="low", order=0, limit_date=date(2026, 12, 1)
    )
    second = Task.objects.create(title="次", priority="high", order=1)
    third = Task.objects.create(
        title="末尾", priority="normal", order=2, limit_date=date(2026, 11, 1)
    )
    for order, expected in [
        ("due", [third, first, second]),
        ("priority", [second, third, first]),
        ("updated", [third, second, first]),
    ]:
        params = {"view": "list", "sort": order}
        listing = client.get(reverse("task_list"), params)
        assert list(listing.context["tasks"]) == expected
        assert "data-move-url=" not in listing.content.decode()
        board = client.get(listing.context["board_url"])
        assert list(board.context["tasks"]) == [first, second, third]
        rows = list(
            csv.reader(
                StringIO(
                    client.get(reverse("task_export"), params).content.decode(
                        "utf-8-sig"
                    )
                )
            )
        )
        assert [int(row[0]) for row in rows[1:]] == [task.pk for task in expected]


def test_legacy_order_accepts_string_ids_and_writes_all_or_nothing(client):
    first = Task.objects.create(title="先頭", order=0, assignee="青木")
    second = Task.objects.create(title="次", order=1)
    url = reverse("save_order")
    values = [str(second.pk), str(first.pk)]
    response = client.post(url, values, content_type="application/json")
    assert response.json()["new_order"] == values
    assert (
        client.post(
            url, [first.pk, 999999], content_type="application/json"
        ).status_code
        == 409
    )
    first.refresh_from_db()
    assert (first.order, first.assignee) == (1, "青木")


def test_card_status_action_keeps_board_filter_and_records_history(client):
    task = Task.objects.create(title="確認依頼")
    response = client.post(
        reverse("task_bulk") + "?status=0&status=4",
        {"tasks": [task.pk], "status": "4", "return_layout": "board"},
    )
    assert response.url == reverse("task_list") + "?status=0&status=4#lane-4"
    task.refresh_from_db()
    assert task.status == 4
    assert task.comments.get().previous_status == 0


def test_removing_filter_keeps_remaining_conditions_and_layout(client):
    result = client.get(
        reverse("task_list"),
        {"view": "list", "status": ["0", "4"], "title": "確認依頼", "unassigned": "on"},
    )
    chips = {label: url for label, _, url in result.context["active_filters"]}
    remaining = client.get(chips["タイトル"]).wsgi_request.GET
    assert remaining.getlist("status") == ["0", "4"]
    assert remaining.get("view") == "list" and remaining.get("unassigned") == "on"
    assert "title" not in remaining


def test_return_to_filtered_list_after_comment_and_edit(client):
    from urllib.parse import urlencode

    task = Task.objects.create(title="要確認", status=1)
    board = "view=list&status=0&status=1"
    suffix = "?" + urlencode({"board": board})
    detail = reverse("task_detail", args=[task.pk]) + suffix
    response = client.post(detail, {"body": "確認中"})
    assert response.url.startswith(detail + "#comment-")
    page = client.get(response.url).content.decode()
    assert 'class="back" href="/task/?view=list&amp;status=0&amp;status=1"' in page
    edit = reverse("task_edit", args=[task.pk]) + suffix
    assert (
        client.post(edit, {"title": "確認済み", "status": 1}).url
        == reverse("task_list") + "?" + board
    )
