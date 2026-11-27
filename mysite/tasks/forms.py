from django import forms
from .statuses import STATUS_CHOICES
from .models import Task


class TaskCommentForm(forms.Form):
    body = forms.CharField(
        label="コメントを書く",
        widget=forms.Textarea(attrs={"rows": 3}),
        error_messages={"required": "コメントを入力してください。"},
    )
    status = forms.TypedChoiceField(
        label="投稿時のステータス",
        choices=(("", "変更しない"), *STATUS_CHOICES),
        required=False,
        coerce=int,
        empty_value=None,
        error_messages={"invalid_choice": "ステータスを選び直してください。"},
    )


class TaskSearchForm(forms.Form):
    title = forms.CharField(label="タイトル", required=False)
    content = forms.CharField(label="本文", required=False)
    status = forms.MultipleChoiceField(
        label="ステータス",
        choices=STATUS_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    limit_date = forms.DateField(
        label="期限", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )


class TaskCreateForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "content", "limit_date", "status"]
        widgets = {
            "limit_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }


class TaskEditForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "content", "limit_date", "status"]
        widgets = {
            "limit_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }
