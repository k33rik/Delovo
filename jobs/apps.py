from django.apps import AppConfig


class JobsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'jobs'
    verbose_name = 'Вакансии и отклики'

    def ready(self):
        # В Django 6.1 пустой пункт выпадающих списков подписан «- Select an option -»,
        # а русского перевода у этой строки нет. Django предлагает задать её здесь.
        from django.db.models import fields

        fields.BLANK_CHOICE_LABEL = '— Выберите из списка —'
