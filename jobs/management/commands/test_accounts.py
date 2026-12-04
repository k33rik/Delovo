import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Profile
from jobs.models import Application, Category, Message, Resume, Vacancy

SEEKER = 'test_seeker'
ORGANIZATION = 'test_org'
CREDENTIALS_FILE = Path(settings.BASE_DIR) / 'test_accounts.local.txt'


class Command(BaseCommand):
    help = (
        'Создаёт тестовых соискателя и организацию с вакансией, откликом и перепиской — '
        'для ручной проверки сайта. Пароли записываются в test_accounts.local.txt.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true', help='Удалить тестовые учётные записи и их данные.')

    @transaction.atomic
    def handle(self, *args, **options):
        User.objects.filter(username__in=[SEEKER, ORGANIZATION]).delete()
        if options['clear']:
            CREDENTIALS_FILE.unlink(missing_ok=True)
            self.stdout.write(self.style.SUCCESS('Тестовые учётные записи удалены.'))
            return

        passwords = {name: secrets.token_urlsafe(12) for name in (SEEKER, ORGANIZATION)}
        seeker = User.objects.create_user(
            SEEKER, 'test_seeker@example.com', passwords[SEEKER], first_name='Тест', last_name='Соискатель',
        )
        Profile.objects.create(user=seeker)
        org = User.objects.create_user(ORGANIZATION, 'test_org@example.com', passwords[ORGANIZATION])
        Profile.objects.create(
            user=org, account_type=Profile.AccountType.ORGANIZATION,
            organization_name='ООО «Тестовая организация»', inn='1234567894',
        )

        category = Category.objects.filter(title='Склад и логистика').first() or Category.objects.first()
        vacancy = Vacancy.objects.create(
            owner=org, category=category, title='Тестовая вакансия: кладовщик',
            company_name='ООО «Тестовая организация»', city='Казань', salary_from=55000, salary_to=65000,
            description='Обязанности:\n• приёмка товара\n\nУсловия:\n• смены 2/2',
            contact_email='test_org@example.com', status=Vacancy.Status.PUBLISHED,
        )
        resume = Resume.objects.create(
            user=seeker, position='Кладовщик', category=category, city='Казань', salary_expected=55000,
            phone='+7 999 888 77 66', skills='1С, погрузчик', work_history='ООО «Ромашка», 2022–2025',
        )
        application = Application.objects.create(
            vacancy=vacancy, applicant=seeker, phone='+7 999 888 77 66', resume=resume,
            cover_letter='Здравствуйте! Работал кладовщиком три года.',
        )
        Message.objects.create(application=application, author=org, text='Здравствуйте! Когда вам удобно прийти?')
        Message.objects.create(application=application, author=seeker, text='В четверг после обеда.')

        CREDENTIALS_FILE.write_text(
            'Тестовые учётные записи для проверки сайта (не настоящие, только для этого компьютера).\n'
            f'Соискатель:  {SEEKER} / {passwords[SEEKER]}\n'
            f'Организация: {ORGANIZATION} / {passwords[ORGANIZATION]}\n'
            'Удалить: .venv\\Scripts\\python manage.py test_accounts --clear\n',
            encoding='utf-8',
        )
        self.stdout.write(self.style.SUCCESS(f'Созданы {SEEKER} и {ORGANIZATION}. Пароли — в {CREDENTIALS_FILE.name}.'))
