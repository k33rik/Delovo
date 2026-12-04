from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile

from .models import Application, Category, Notification, Vacancy
from .slugs import make_slug

PASSWORD = 'Надёжный-пароль-2026'


class SlugTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = User.objects.create_user('org', 'org@example.com', PASSWORD)
        Profile.objects.create(user=cls.org, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО "Фемили"', inn='1234567894')
        # Логин — почта, имя кириллицей: в адресе переписки не должно быть ни того, ни другого.
        cls.seeker = User.objects.create_user('ivan@example.com', 'ivan@example.com', PASSWORD,
                                              first_name='Иван', last_name='Щукин')
        cls.category = Category.objects.create(title='Склад и логистика')
        cls.vacancy = cls.make_vacancy('Кладовщик', 'Самара')
        cls.application = Application.objects.create(vacancy=cls.vacancy, applicant=cls.seeker, phone='+7 999 888 77 66')

    @classmethod
    def make_vacancy(cls, title, city):
        return Vacancy.objects.create(
            owner=cls.org, category=cls.category, title=title, company_name='ООО "Фемили"',
            city=city, description='Приёмка товара.', status=Vacancy.Status.PUBLISHED,
        )

    def test_transliteration(self):
        self.assertEqual(make_slug('Бариста Казань', 'x', 140), 'barista-kazan')
        self.assertEqual(make_slug('Щёлково, ЮЖНЫЙ подъезд', 'x', 140), 'shchelkovo-yuzhnyy-podezd')
        self.assertEqual(make_slug('123', 'vacancy', 140), 'vacancy-123')
        self.assertEqual(make_slug('', 'vacancy', 140), 'vacancy')

    def test_slugs_are_latin_unique_and_stable(self):
        self.assertEqual(self.vacancy.slug, 'kladovshchik-samara')
        self.assertEqual(self.make_vacancy('Кладовщик', 'Самара').slug, 'kladovshchik-samara-2')
        self.assertEqual(self.make_vacancy('New', '').slug, 'new-2')  # /vacancies/new/ занят
        self.assertEqual(self.org.profile.slug, 'ooo-femili')
        self.assertEqual(self.category.slug, 'sklad-i-logistika')
        self.vacancy.title = 'Старший кладовщик'
        self.vacancy.save()
        self.assertEqual(self.vacancy.slug, 'kladovshchik-samara')

    def test_seekers_have_no_slug(self):
        first = Profile.objects.create(user=User.objects.create_user('a', 'a@example.com', PASSWORD))
        second = Profile.objects.create(user=User.objects.create_user('b', 'b@example.com', PASSWORD))
        self.assertIsNone(first.slug)
        self.assertIsNone(second.slug)

    def test_pages_open_by_slug(self):
        self.assertEqual(self.vacancy.get_absolute_url(), '/vacancies/kladovshchik-samara/')
        self.assertContains(self.client.get(self.vacancy.get_absolute_url()), 'Кладовщик')
        self.assertContains(self.client.get('/organizations/ooo-femili/'), 'ООО &quot;Фемили&quot;')
        response = self.client.get(reverse('jobs:vacancy_list'), {'category': 'sklad-i-logistika'})
        self.assertEqual(response.context['page_obj'].paginator.count, 1)
        self.assertEqual(self.category.get_absolute_url(), '/vacancies/?category=sklad-i-logistika')

    def test_chat_url_has_no_login_or_ids(self):
        self.assertEqual(self.application.slug, 'ivan-shchukin')
        url = self.application.get_chat_url()
        self.assertEqual(url, '/vacancies/kladovshchik-samara/chat/ivan-shchukin/')
        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(url).status_code, 200)
        nameless = User.objects.create_user('petr', 'petr@example.com', PASSWORD)
        other = Application.objects.create(vacancy=self.vacancy, applicant=nameless, phone='+7 999 888 77 55')
        self.assertEqual(other.slug, 'soiskatel')

    def test_old_numeric_links_redirect(self):
        self.assertRedirects(self.client.get(f'/vacancies/{self.vacancy.pk}/'), self.vacancy.get_absolute_url(),
                             status_code=301)
        self.client.force_login(self.org)
        self.assertRedirects(
            self.client.get(f'/vacancies/{self.vacancy.pk}/applications/'),
            reverse('jobs:vacancy_applications', args=[self.vacancy.slug]), status_code=301,
        )
        self.assertRedirects(self.client.get(f'/organizations/{self.org.pk}/reviews/'),
                             '/organizations/ooo-femili/reviews/', status_code=301)
        self.assertRedirects(self.client.get(f'/applications/{self.application.pk}/chat/'),
                             self.application.get_chat_url(), status_code=301)

    def test_old_chat_link_hidden_from_strangers(self):
        url = f'/applications/{self.application.pk}/chat/'
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(User.objects.create_user('stranger', 'stranger@example.com', PASSWORD))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_notification_links_use_slugs(self):
        self.client.force_login(self.seeker)
        self.client.post(self.application.get_chat_url(), {'text': 'Здравствуйте!'})
        notification = Notification.objects.get(user=self.org)
        self.assertEqual(notification.url, self.application.get_chat_url())
