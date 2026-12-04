from django.db import migrations, models

from jobs.slugs import unique_slug

SLUG_HELP = 'Часть адреса страницы латиницей. Заполняется сам при создании; после публикации лучше не менять — старые ссылки перестанут работать.'


def fill_slugs(apps, schema_editor):
    Category = apps.get_model('jobs', 'Category')
    Vacancy = apps.get_model('jobs', 'Vacancy')
    for category in Category.objects.order_by('pk'):
        category.slug = unique_slug(Category.objects, category.title, 'sfera', 110, category.pk)
        category.save(update_fields=['slug'])
    for vacancy in Vacancy.objects.order_by('pk'):
        vacancy.slug = unique_slug(Vacancy.objects, f'{vacancy.title} {vacancy.city}', 'vacancy', 140, vacancy.pk)
        vacancy.save(update_fields=['slug'])


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0010_review'),
    ]

    operations = [
        migrations.AddField(
            model_name='category',
            name='slug',
            field=models.SlugField(blank=True, default='', max_length=110, verbose_name='Адрес', help_text=SLUG_HELP),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='vacancy',
            name='slug',
            field=models.SlugField(blank=True, default='', max_length=140, verbose_name='Адрес', help_text=SLUG_HELP),
            preserve_default=False,
        ),
        migrations.RunPython(fill_slugs, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='category',
            name='slug',
            field=models.SlugField(blank=True, max_length=110, unique=True, verbose_name='Адрес', help_text=SLUG_HELP),
        ),
        migrations.AlterField(
            model_name='vacancy',
            name='slug',
            field=models.SlugField(blank=True, max_length=140, unique=True, verbose_name='Адрес', help_text=SLUG_HELP),
        ),
    ]
