import json
import pytest
from freezegun import freeze_time
from django.urls import reverse
from .models import Task
from datetime import date


@pytest.mark.django_db
def test_create_task(client):
    # arrange
    url = reverse("task_create")

    # act
    response = client.post(
        url,
        {
            "title": "テストタイトル",
            "content": "テストコンテンツ",
            "limit_date": "2024-04-23",
            "status": 0,
        },
    )
    task = Task.objects.first()

    # assert
    assert response.status_code == 302
    assert Task.objects.count() == 1
    assert task.title == "テストタイトル"
    assert task.content == "テストコンテンツ"
    assert task.limit_date == date(2024, 4, 23)
    assert task.status == 0
    assert task.created_user_id is None
    assert task.updated_user_id is None
    assert client.get(reverse("task_detail", args=[task.pk])).status_code == 200


@pytest.mark.django_db
def test_edit_task(client, django_user_model):
    # arrange
    from .factories import TaskFactory

    original_author = django_user_model.objects.create(username="original_author")
    task = TaskFactory(
        created_user=original_author,
        updated_user=original_author,
        title="編集前タイトル",
        content="編集前コンテンツ",
        limit_date=date(2024, 4, 23),
        status=0,
    )

    # act
    url = reverse("task_edit", kwargs={"pk": task.pk})

    response = client.post(
        url,
        {
            "title": "編集後タイトル",
            "content": "編集後コンテンツ",
            "limit_date": "2024-04-24",
            "status": 1,
        },
    )
    actual = Task.objects.get(pk=task.pk)

    # assert
    assert response.status_code == 302
    assert actual.title == "編集後タイトル"
    assert actual.content == "編集後コンテンツ"
    assert actual.limit_date == date(2024, 4, 24)
    assert actual.status == 1
    assert actual.created_user_id == original_author.pk
    assert actual.updated_user_id is None


@pytest.mark.django_db
def test_delete_task(client):
    # arrange
    from .factories import TaskFactory

    task = TaskFactory()

    # act
    url = reverse("task_delete", kwargs={"pk": task.pk})

    assert client.get(url).status_code == 405
    response = client.post(url)

    # assert
    assert response.status_code == 302
    assert Task.objects.count() == 0
    assert not Task.objects.filter(pk=task.pk).exists()


@pytest.mark.django_db
def test_board_shows_separate_review_lanes_before_completed_tasks(client):
    from .factories import TaskFactory

    pending = TaskFactory(status=0)
    active = TaskFactory(status=1)
    done = TaskFactory(status=2)
    requested_review = TaskFactory(status=4)
    self_review = TaskFactory(status=3)
    response = client.get(reverse("task_list"))
    assert response.context["columns"] == [
        (0, "まだ", [pending]),
        (1, "ぼちぼち", [active]),
        (4, "みてもらう", [requested_review]),
        (3, "みなおし中", [self_review]),
        (2, "おわった", [done]),
    ]


@pytest.mark.django_db
def test_switch_layout_keeps_filter(client):
    from .factories import TaskFactory

    match = TaskFactory(title="調査", status=1)
    TaskFactory(title="別件", status=1)
    response = client.get(reverse("task_list"), {"title": "調査", "status": ["0", "1"]})
    listing = client.get(response.context["list_url"])
    assert listing.context["layout"] == "list"
    assert list(listing.context["tasks"]) == [match]
    board = client.get(listing.context["board_url"])
    assert board.context["layout"] == "board"
    assert list(board.context["tasks"]) == [match]


@pytest.mark.django_db
def test_board_move_preserves_hidden_tasks_and_rejects_stale_target(client):
    from .factories import TaskFactory

    moving = TaskFactory(status=0, order=0)
    hidden = TaskFactory(status=1, order=1)
    target = TaskFactory(status=1, order=2)
    url = reverse("task_move", args=[moving.pk])
    assert client.post(url, {"status": 1, "before": target.pk}).status_code == 200
    moving.refresh_from_db()
    assert moving.status == 1
    assert list(Task.objects.order_by("order")) == [hidden, moving, target]
    assert client.post(url, {"status": 0, "before": target.pk}).status_code == 409
    moving.refresh_from_db()
    assert moving.status == 1
    for status in (4, 3, 2):
        assert client.post(url, {"status": status}).status_code == 200
        moving.refresh_from_db()
        assert moving.status == status
    assert list(Task.objects.order_by("order")) == [hidden, target, moving]


@pytest.mark.django_db
def test_save_order(client):
    """並び順が適切に保存されることを確認する

    FIXME: parametrizeでtest_save_order_not_changeと一緒に書き直す
    """
    # arrange
    from .factories import TaskFactory

    task1 = TaskFactory()
    task2 = TaskFactory()

    # act
    url = reverse("save_order")
    response = client.post(
        url, json.dumps([task2.pk, task1.pk]), content_type="application/json"
    )

    # assert
    assert response.status_code == 200
    task1.refresh_from_db()
    task2.refresh_from_db()

    assert task2.order == 0
    assert task1.order == 1


@pytest.mark.django_db
def test_save_order_not_change(client):
    """並び順が変更されないことを確認する

    FIXME: parametrizeでtest_save_orderと一緒に書き直す
    """
    # arrange
    from .factories import TaskFactory

    task1 = TaskFactory(order=0)
    task2 = TaskFactory(order=1)

    # act
    url = reverse("save_order")
    response = client.post(
        url, json.dumps([task2.pk, task1.pk]), content_type="application/json"
    )

    # assert
    assert response.status_code == 200
    task1.refresh_from_db()
    task2.refresh_from_db()

    assert task2.order == 0
    assert task1.order == 1


@pytest.mark.django_db
def test_save_order_http_method_get(client):
    # arrange
    url = reverse("save_order")

    # act
    response = client.get(url)

    # assert
    assert response.status_code == 405


@pytest.mark.django_db
def test_comment_timeline_groups_by_local_day_and_task(client):
    from .factories import TaskFactory

    task = TaskFactory()
    other = TaskFactory()
    other.comments.create(body="別のチケットの記録")
    url = reverse("task_detail", args=[task.pk])
    with freeze_time("2026-11-26 14:59:00+00:00"):
        client.post(url, {"body": "調査を開始"})
    with freeze_time("2026-11-26 15:01:00+00:00"):
        response = client.post(url, {"body": "確認できたこと\n<完了>"})
    latest = task.comments.last()
    assert response.status_code == 302
    assert response.url == f"{url}#comment-{latest.pk}"
    timeline = client.get(url).content.decode()
    first_day = timeline.index("<h3>2026年11月26日</h3>")
    next_day = timeline.index("<h3>2026年11月27日</h3>")
    assert first_day < timeline.index("調査を開始") < next_day
    assert next_day < timeline.index("確認できたこと\n&lt;完了&gt;")
    assert "別のチケットの記録" not in timeline
    assert task.comments.count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("body", "status", "error"),
    [
        (" \n ", "2", "コメントを入力してください。"),
        ("確認しました", "7", "ステータスを選び直してください。"),
    ],
)
def test_invalid_comment_submission_preserves_task(client, body, status, error):
    from .factories import TaskFactory

    task = TaskFactory()
    response = client.post(reverse("task_detail", args=[task.pk]), {"body": body, "status": status})
    assert response.status_code == 200
    assert error in response.content.decode()
    task.refresh_from_db()
    assert task.status == 0
    assert not task.comments.exists()


@pytest.mark.django_db
def test_comment_status_changes_appear_in_history_and_on_board(client):
    task = Task.objects.create(title="公開手順の確認", status=1)
    url = reverse("task_detail", args=[task.pk])
    for body, previous, new in [
        ("確認を依頼", 1, 4),
        ("指摘を見直す", 4, 3),
        ("確認完了", 3, 2),
        ("再確認が必要", 2, 0),
    ]:
        response = client.post(url, {"body": body, "status": str(new)})
        comment = task.comments.get(body=body)
        assert response.url == f"{url}#comment-{comment.pk}"
        assert (comment.previous_status, comment.new_status) == (previous, new)
        board = client.get(reverse("task_list")).context["columns"]
        assert [items for value, _, items in board if value == new] == [[task]]
    timeline = client.get(url).content.decode()
    assert timeline.count("ステータス変更") == 4
    assert timeline.index("ぼちぼち</span>") < timeline.index("みてもらう</span>") < timeline.index("確認を依頼")
    assert timeline.rindex("みてもらう</span>") < timeline.index("みなおし中</span>") < timeline.index("指摘を見直す")
    assert timeline.rindex("みなおし中</span>") < timeline.index("おわった</span>") < timeline.index("確認完了")
    assert timeline.rindex("おわった</span>") < timeline.rindex("まだ</span>") < timeline.index("再確認が必要")


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["", "1"])
def test_comment_without_status_change_only_adds_body(client, status):
    task = Task.objects.create(title="議事録の作成", status=1)
    updated_at = task.updated_at
    url = reverse("task_detail", args=[task.pk])
    response = client.post(url, {"body": "メモを追記", "status": status})
    comment = task.comments.get()
    assert response.url == f"{url}#comment-{comment.pk}"
    assert (comment.previous_status, comment.new_status) == (None, None)
    task.refresh_from_db()
    assert (task.status, task.updated_at) == (1, updated_at)
    assert "ステータス変更" not in client.get(url).content.decode()
