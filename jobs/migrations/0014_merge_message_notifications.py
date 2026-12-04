"""Одно уведомление на переписку: схлопываем накопившиеся «Новое сообщение…» по одной переписке в одно."""
import re

from django.db import migrations

PREFIX = 'Новое сообщение '


def plural(number, one, few, many):
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many


def merge(apps, schema_editor):
    Notification = apps.get_model('jobs', 'Notification')
    groups = {}
    for item in Notification.objects.filter(url__regex=r'^/vacancies/[^/]+/chat/[^/]+/$').order_by('-created_at', '-id'):
        groups.setdefault((item.user_id, item.url), []).append(item)
    for items in groups.values():
        if len(items) < 2:
            continue
        newest, older = items[0], items[1:]
        unread = sum(not item.is_read for item in items)
        if unread > 1 and newest.text.startswith(PREFIX):
            words = f'{plural(unread, "новое", "новых", "новых")} {plural(unread, "сообщение", "сообщения", "сообщений")}'
            newest.text = re.sub(f'^{PREFIX}', f'{unread} {words} ', newest.text)
        newest.is_read = unread == 0
        newest.save(update_fields=['text', 'is_read'])
        Notification.objects.filter(pk__in=[item.pk for item in older]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0013_application_slug'),
    ]

    operations = [
        migrations.RunPython(merge, migrations.RunPython.noop),
    ]
