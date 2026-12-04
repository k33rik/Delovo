import json
import re
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .cities import city_options
from .models import Category, Vacancy, normalize

PASSWORD = 'Надёжный-пароль-2026'


class UserCityTests(TestCase):
    """Город из шапки: вакансии этого города идут первыми в списке, на главной и в подборе."""

    @classmethod
    def setUpTestData(cls):
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD)  # без профиля
        category = Category.objects.create(title='Склад и логистика')
        now = timezone.now()
        cls.vacancies = {}
        # Казанские — самые старые, чтобы без выбора города они оказались в конце списка.
        for index, (title, city) in enumerate([
            ('Грузчик', 'Казань'), ('Кладовщик', 'Казань'),
            ('Водитель', 'Москва'), ('Курьер', 'Самара'), ('Упаковщик', 'Москва'), ('Комплектовщик', 'Уфа'),
        ]):
            vacancy = Vacancy.objects.create(
                category=category, title=title, company_name='ООО «Склад»', city=city,
                description='Работа на складе.', status=Vacancy.Status.PUBLISHED,
            )
            Vacancy.objects.filter(pk=vacancy.pk).update(created_at=now - timedelta(days=10 - index))
            cls.vacancies[title] = vacancy

    def set_city(self, city, **extra):
        return self.client.post(reverse('accounts:city'), {'city': city, 'next': '/vacancies/', **extra})

    def test_guest_has_no_city_button_and_cannot_set_city(self):
        response = self.client.get(reverse('jobs:home'))
        self.assertNotContains(response, 'id="city-modal"')
        response = self.set_city('Казань')
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('accounts:city')}")

    def test_set_city_creates_profile_and_uses_site_spelling(self):
        self.client.force_login(self.seeker)
        self.assertContains(self.client.get(reverse('jobs:home')), 'Ваш город')
        response = self.set_city('  казань ')
        self.assertRedirects(response, '/vacancies/')
        self.seeker.refresh_from_db()
        self.assertEqual(self.seeker.profile.city, 'Казань')
        self.assertEqual(self.seeker.profile.account_type, Profile.AccountType.SEEKER)
        response = self.client.get(reverse('jobs:home'))
        self.assertContains(response, '<span class="city-toggle-name">Казань</span>', html=True)
        # Enter в поле нажимает первую кнопку формы — это должна быть «Сохранить», а не сброс.
        html = response.content.decode()
        start = html.index('<form class="modal-content"')
        city_form = html[start:html.index('</form>', start)]
        own_buttons = [tag for tag in re.findall(r'<button[^>]*type="submit"[^>]*>[^<]*', city_form)
                       if 'form="' not in tag]
        self.assertIn('Сохранить', own_buttons[0])

    def test_unknown_city_is_saved_with_hint_and_reset_clears(self):
        self.client.force_login(self.seeker)
        response = self.set_city('Тында')
        self.assertContains(self.client.get('/vacancies/'), 'Вакансий в этом городе пока нет')
        self.assertEqual(User.objects.get(pk=self.seeker.pk).profile.city, 'Тында')
        self.set_city('Тында', reset='1')
        self.assertEqual(User.objects.get(pk=self.seeker.pk).profile.city, '')
        self.assertEqual(response.status_code, 302)

    def test_city_list_has_russian_cities_and_vacancy_counts(self):
        options = {option['name']: option['count'] for option in city_options()}
        self.assertEqual(options['Казань'], 2)
        self.assertEqual(options['Москва'], 2)
        self.assertEqual(options['Ульяновск'], 0)  # из справочника, вакансий там нет
        self.assertIn('Улан-Удэ', options)
        names = list(options)
        self.assertEqual(names, sorted(names, key=normalize))
        # Список уходит в окно выбора города как JSON для static/js/city.js.
        self.client.force_login(self.seeker)
        html = self.client.get(reverse('jobs:home')).content.decode()
        script = re.search(r'<script id="city-options-data" type="application/json">(.*?)</script>', html)
        self.assertIn({'name': 'Улан-Удэ', 'count': 0}, json.loads(script.group(1)))

    def test_city_from_directory_gets_proper_spelling(self):
        self.client.force_login(self.seeker)
        self.set_city('ульяновск')
        self.assertEqual(User.objects.get(pk=self.seeker.pk).profile.city, 'Ульяновск')
        self.assertContains(self.client.get('/vacancies/'), 'Вакансий в этом городе пока нет')

    def test_only_post_and_no_foreign_redirect(self):
        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(reverse('accounts:city')).status_code, 405)
        response = self.client.post(reverse('accounts:city'), {'city': 'Казань', 'next': 'https://evil.example/'})
        self.assertRedirects(response, reverse('jobs:home'))

    def test_vacancy_list_puts_own_city_first(self):
        titles = lambda response: [v.title for v in response.context['page_obj']]  # noqa: E731
        self.client.force_login(self.seeker)
        self.assertEqual(titles(self.client.get('/vacancies/'))[-2:], ['Кладовщик', 'Грузчик'])
        self.set_city('Казань')
        response = self.client.get('/vacancies/')
        self.assertEqual(titles(response), ['Кладовщик', 'Грузчик', 'Комплектовщик', 'Упаковщик', 'Курьер', 'Водитель'])
        self.assertContains(response, 'Сначала — в городе Казань')
        # Город в фильтре важнее: показываем только его, без подсказки о своём городе.
        response = self.client.get('/vacancies/', {'city': 'Москва'})
        self.assertEqual(titles(response), ['Упаковщик', 'Водитель'])
        self.assertNotContains(response, 'Сначала — в городе')

    def test_home_shows_own_city_first(self):
        self.client.force_login(self.seeker)
        self.set_city('Казань')
        response = self.client.get(reverse('jobs:home'))
        featured = [v.city for v in response.context['featured']]
        self.assertEqual(len(featured), 3)
        self.assertEqual(featured[:2], ['Казань', 'Казань'])  # оба казанских, третья — из другого города
        self.assertNotEqual(featured[2], 'Казань')

    def test_job_match_prefills_city(self):
        self.client.force_login(self.seeker)
        self.set_city('Казань')
        response = self.client.get(reverse('jobs:job_match'))
        self.assertEqual(response.context['form']['city'].value(), 'Казань')
        # С ответами в адресе город берётся из ответов, а не из профиля.
        response = self.client.get(reverse('jobs:job_match'), {'city': 'Москва', 'experience': '6+'})
        self.assertEqual(response.context['form']['city'].value(), 'Москва')
