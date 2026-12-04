"""Поиск по началу слова: индекс « слово слово …» без знаков препинания (см. models.build_search_index)."""
import re

from django.db import migrations


def build_search_index(*texts):
    words = []
    for text in texts:
        words += re.findall(r'\w+', (text or '').lower().replace('ё', 'е'))
    return ''.join(f' {word}' for word in words)


def rebuild(apps, schema_editor):
    Vacancy = apps.get_model('jobs', 'Vacancy')
    for vacancy in Vacancy.objects.only('title', 'company_name', 'city', 'description').iterator():
        index = build_search_index(vacancy.title, vacancy.company_name, vacancy.city, vacancy.description)
        Vacancy.objects.filter(pk=vacancy.pk).update(search_index=index)


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0014_merge_message_notifications'),
    ]

    operations = [
        migrations.RunPython(rebuild, migrations.RunPython.noop),
    ]
