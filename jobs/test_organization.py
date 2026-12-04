from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile

from .models import Category, Vacancy

PASSWORD = 'Надёжный-пароль-2026'


class OrganizationPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = User.objects.create_user('org', 'org@example.com', PASSWORD)
        Profile.objects.create(user=cls.org, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Склад»', inn='1234567894')
        other = User.objects.create_user('other', 'other@example.com', PASSWORD)
        Profile.objects.create(user=other, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Другая»', inn='1234567894')
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD)
        category = Category.objects.create(title='Склад и логистика')

        def vacancy(owner, title, city, status=Vacancy.Status.PUBLISHED):
            return Vacancy.objects.create(
                owner=owner, category=category, title=title, company_name='ООО «Склад»',
                city=city, description='Приёмка товара.', status=status,
            )

        cls.storekeeper = vacancy(cls.org, 'Кладовщик', 'Самара')
        vacancy(cls.org, 'Грузчик', 'Казань')
        vacancy(cls.org, 'Водитель на проверке', 'Самара', Vacancy.Status.MODERATION)
        vacancy(cls.org, 'Старая вакансия', 'Самара', Vacancy.Status.ARCHIVED)
        vacancy(other, 'Чужая вакансия', 'Москва')
        Vacancy.objects.create(  # без владельца, например заведена администратором
            category=category, title='Безхозная', company_name='ООО «Внешняя»', city='Уфа',
            description='Текст.', status=Vacancy.Status.PUBLISHED,
        )

    def test_shows_only_published_vacancies_and_count(self):
        response = self.client.get(reverse('jobs:organization', args=[self.org.profile.slug]))
        self.assertContains(response, 'ООО «Склад»')
        self.assertEqual(response.context['page_obj'].paginator.count, 2)
        self.assertContains(response, 'открытые вакансии')
        self.assertContains(response, 'Кладовщик')
        self.assertContains(response, 'Грузчик')
        self.assertNotContains(response, 'Водитель на проверке')
        self.assertNotContains(response, 'Старая вакансия')
        self.assertNotContains(response, 'Чужая вакансия')
        self.assertEqual(list(response.context['cities']), ['Казань', 'Самара'])

    def test_seeker_or_missing_user_is_404(self):
        self.assertEqual(self.client.get(reverse('jobs:organization', args=['seeker'])).status_code, 404)
        self.assertEqual(self.client.get(reverse('jobs:organization', args=['no-such-org'])).status_code, 404)
        self.assertEqual(self.client.get(f'/organizations/{self.seeker.pk}/').status_code, 404)

    def test_company_name_links_to_organization(self):
        url = reverse('jobs:organization', args=[self.org.profile.slug])
        self.assertContains(self.client.get(reverse('jobs:vacancy_list')), f'href="{url}"')
        self.assertContains(self.client.get(self.storekeeper.get_absolute_url()), f'href="{url}"')
        # У вакансии без владельца нет страницы организации — название без ссылки.
        response = self.client.get(reverse('jobs:vacancy_list'), {'q': 'Безхозная'})
        self.assertContains(response, 'ООО «Внешняя»')
        self.assertNotContains(response, 'class="employer-link"')

    def test_owner_sees_hint_about_hidden_vacancies(self):
        self.client.force_login(self.org)
        response = self.client.get(reverse('jobs:organization', args=[self.org.profile.slug]))
        self.assertContains(response, 'Так вашу страницу видят соискатели')
