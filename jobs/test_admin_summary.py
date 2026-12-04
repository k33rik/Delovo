from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .admin_summary import build_admin_summary
from .models import Application, Category, Feedback, Vacancy

PASSWORD = 'Sl0zhnyi-parol!'


class AdminSummaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        cls.admin = User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        cls.org = User.objects.create_user('org', 'org@example.com', PASSWORD)
        Profile.objects.create(user=cls.org, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Склад»', inn='1234567894')
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD)
        old_user = User.objects.create_user('old', 'old@example.com', PASSWORD)
        User.objects.filter(pk=cls.admin.pk).update(date_joined=now - timedelta(days=30))
        User.objects.filter(pk=old_user.pk).update(date_joined=now - timedelta(days=10))

        category = Category.objects.create(title='Склад и логистика')

        def vacancy(title, days_ago, **extra):
            fields = {'owner': cls.org, 'company_name': 'ООО «Склад»', 'city': 'Самара',
                      'description': 'Приёмка товара.', **extra}
            item = Vacancy.objects.create(category=category, title=title, **fields)
            Vacancy.objects.filter(pk=item.pk).update(created_at=now - timedelta(days=days_ago))
            return item

        vacancy('Кладовщик', 3)
        vacancy('Грузчик', 1)
        published = vacancy('Водитель', 9, status=Vacancy.Status.PUBLISHED)

        application = Application.objects.create(vacancy=published, applicant=cls.seeker, phone='+7 999 888 77 66')
        Application.objects.filter(pk=application.pk).update(created_at=now - timedelta(days=12))
        Application.objects.create(vacancy=published, applicant=old_user, phone='+7 999 888 77 55')

        Feedback.objects.create(email='a@example.com', subject='Вопрос', text='Текст')
        Feedback.objects.create(email='b@example.com', subject='Решено', text='Текст', is_resolved=True)

    def test_counts(self):
        summary = build_admin_summary()
        self.assertEqual(summary['moderation_count'], 2)
        self.assertEqual(summary['moderation_waiting_days'], 3)
        self.assertEqual(summary['feedback_count'], 1)
        users, vacancies, applications = summary['week']
        self.assertEqual((users.count, users.previous), (2, 1))
        self.assertEqual(users.note, 'из них организаций: 1')
        self.assertEqual((vacancies.count, vacancies.previous), (2, 1))
        self.assertEqual((applications.count, applications.previous, applications.delta), (1, 1, 0))

    def test_shown_on_admin_index(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, 'Сводка')
        self.assertContains(response, '<span class="dl-summary-number">2</span> вакансии ждут проверки')
        self.assertContains(response, 'самая давняя 3 дня')
        self.assertContains(response, '?status__exact=moderation')
        self.assertContains(response, '<span class="dl-summary-number">1</span> обращение без ответа')

    def test_links_open_filtered_lists(self):
        self.client.force_login(self.admin)
        for row in build_admin_summary()['week']:
            response = self.client.get(row.url)
            self.assertEqual(response.status_code, 200, row.title)
            self.assertEqual(response.context['cl'].result_count, row.count, row.title)

    def test_empty_site(self):
        Vacancy.objects.all().delete()
        Feedback.objects.all().delete()
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, 'Вакансий на проверке нет.')
        self.assertContains(response, 'Нерешённых обращений нет.')
