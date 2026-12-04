"""Ссылки в уже созданных уведомлениях — со слагами вместо номеров."""
import re
from urllib.parse import quote

from django.db import migrations


def rewrite_urls(apps, schema_editor):
    Notification = apps.get_model('jobs', 'Notification')
    Vacancy = apps.get_model('jobs', 'Vacancy')
    Application = apps.get_model('jobs', 'Application')
    Profile = apps.get_model('accounts', 'Profile')

    def vacancy_slug(pk):
        return Vacancy.objects.filter(pk=pk).values_list('slug', flat=True).first()

    def chat(match):
        application = Application.objects.filter(pk=match[1]).select_related('vacancy', 'applicant').first()
        if not application:
            return match[0]
        return f'/vacancies/{application.vacancy.slug}/chat/{quote(application.applicant.username)}/'

    def organization(match):
        slug = Profile.objects.filter(user_id=match[1]).values_list('slug', flat=True).first()
        return f'/organizations/{slug}/{match[2]}' if slug else match[0]

    def vacancy(match):
        slug = vacancy_slug(match[1])
        return f'/vacancies/{slug}/{match[2]}' if slug else match[0]

    rules = [
        (re.compile(r'^/applications/(\d+)/chat/$'), chat),
        (re.compile(r'^/organizations/(\d+)/(.*)$'), organization),
        (re.compile(r'^/vacancies/(\d+)/(.*)$'), vacancy),
    ]
    for notification in Notification.objects.exclude(url=''):
        for pattern, replace in rules:
            url = pattern.sub(replace, notification.url)
            if url != notification.url:
                notification.url = url
                notification.save(update_fields=['url'])
                break


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0011_category_vacancy_slug'),
        ('accounts', '0003_profile_slug'),
    ]

    operations = [
        migrations.RunPython(rewrite_urls, migrations.RunPython.noop),
    ]
