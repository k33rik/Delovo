from django.db import migrations, models

from jobs.slugs import unique_slug


def fill_slugs(apps, schema_editor):
    Profile = apps.get_model('accounts', 'Profile')
    for profile in Profile.objects.filter(account_type='organization').select_related('user').order_by('pk'):
        profile.slug = unique_slug(
            Profile.objects, profile.organization_name or profile.user.username, 'organization', 110, profile.pk,
        )
        profile.save(update_fields=['slug'])


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_profile'),
    ]

    operations = [
        migrations.AddField(
            model_name='profile',
            name='slug',
            field=models.SlugField(
                blank=True, max_length=110, null=True, unique=True, verbose_name='Адрес страницы организации',
                help_text='Латиницей, заполняется сам из названия; только у организаций. После публикации лучше не менять.',
            ),
        ),
        migrations.RunPython(fill_slugs, migrations.RunPython.noop),
    ]
