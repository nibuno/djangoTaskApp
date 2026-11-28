from .models import TaskComment


def display_value(task, field):
    if field.choices:
        return getattr(task, f"get_{field.name}_display")()
    if field.name == "parent" and task.parent_id:
        return f"#{task.parent_id}"
    value = getattr(task, field.name)
    return "未設定" if value is None or value == "" else str(value)


def record_edit(task, previous, fields):
    """Record the values that actually changed, using the existing timeline."""
    lines = []
    old_status = None
    for name in fields:
        field = task._meta.get_field(name)
        if getattr(task, field.attname) == getattr(previous, field.attname):
            continue
        if name == "status":
            old_status = previous.status
        elif name == "content":
            lines.append("本文を編集")
        else:
            old = display_value(previous, field)
            new = display_value(task, field)
            lines.append(f"{field.verbose_name}：{old} → {new}")
    if lines or old_status is not None:
        TaskComment.objects.create(
            task=task,
            body="\n".join(lines),
            previous_status=old_status,
            new_status=task.status if old_status is not None else None,
        )
