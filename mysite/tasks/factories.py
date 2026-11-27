import factory
from tasks.models import Task
import datetime


class TaskFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Task

    title = "テストタイトル"
    content = "テストコンテンツ"
    status = 0
    order = 0
    limit_date = factory.LazyFunction(datetime.date.today)
    created_at = factory.LazyFunction(datetime.datetime.now)
    updated_at = factory.LazyFunction(datetime.datetime.now)
