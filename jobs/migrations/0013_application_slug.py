"""Слаг отклика для адреса переписки (из имени соискателя) и ссылки в уведомлениях на новый адрес."""
import re
from urllib.parse import unquote

from django.db import migrations, models

from jobs.slugs import unique_slug


def fill_slugs(apps, schema_editor):
    Application = apps.get_model('jobs', 'Application')
    for application in Application.objects.select_related('applicant').order_by('pk'):
        full_name = f'{application.applicant.first_name} {application.applicant.last_name}'.strip()
        application.slug = unique_slug(
            Application.objects.filter(vacancy_id=application.vacancy_id), full_name, 'soiskatel', 110, application.pk,
        )
        application.save(update_fields=['slug'])


def rewrite_urls(apps, schema_editor):
    # 0012 записала адреса переписки с логином: /vacancies/<слаг>/chat/<логин>/.
    Notification = apps.get_model('jobs', 'Notification')
    Application = apps.get_model('jobs', 'Application')
    pattern = re.compile(r'^/vacancies/([^/]+)/chat/([^/]+)/$')
    for notification in Notification.objects.filter(url__contains='/chat/'):
        match = pattern.match(notification.url)
        if not match:
            continue
        application = Application.objects.filter(
            vacancy__slug=match[1], applicant__username=unquote(match[2]),
        ).first()
        if application:
            notification.url = f'/vacancies/{match[1]}/chat/{application.slug}/'
            notification.save(update_fields=['url'])


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0012_notification_slug_urls'),
    ]

    operations = [
        migrations.AddField(
            model_name='application',
            name='slug',
            field=models.SlugField(
                blank=True, max_length=110, verbose_name='Адрес переписки',
                help_text='Латиницей из имени соискателя, уникален в пределах вакансии. Заполняется сам.',
            ),
        ),
        migrations.RunPython(fill_slugs, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='application',
            constraint=models.UniqueConstraint(fields=('vacancy', 'slug'), name='unique_application_slug_per_vacancy'),
        ),
        migrations.RunPython(rewrite_urls, migrations.RunPython.noop),
    ]
