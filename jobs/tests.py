from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile

from .comparison import MAX_COMPARED, compare_vacancies
from .forms import VacancyForm, format_ru_phone
from .models import Application, Category, Favorite, Vacancy

PASSWORD = 'Надёжный-пароль-2026'


class JobsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.employer = User.objects.create_user('employer', 'employer@example.com', PASSWORD)
        Profile.objects.create(
            user=cls.employer, account_type=Profile.AccountType.ORGANIZATION,
            organization_name='ООО «Склад»', inn='1234567894',
        )
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD)
        cls.category = Category.objects.create(title='Транспорт и водители')
        cls.published = Vacancy.objects.create(
            owner=cls.employer, category=cls.category, title='Водитель погрузчика',
            company_name='ООО «Склад»', city='Казань', salary_from=60000,
            description='Работа на складе, смены 2/2.', contact_email='hr@example.com',
            status=Vacancy.Status.PUBLISHED,
        )
        cls.hidden = Vacancy.objects.create(
            owner=cls.employer, category=cls.category, title='Кладовщик',
            company_name='ООО «Склад»', city='Казань',
            description='Приёмка товара.', contact_email='hr@example.com',
        )

    def vacancy_data(self, **overrides):
        data = {
            'title': 'Продавец-консультант', 'category': self.category.pk,
            'company_name': 'Магазин «Уют»', 'city': 'Самара',
            'employment': 'full', 'schedule': 'shifts', 'experience': 'none',
            'salary_from': '45000', 'salary_to': '60000',
            'description': 'Консультировать покупателей.', 'contact_email': 'shop@example.com',
            'contact_phone': '+7 900 123-45-67',
        }
        data.update(overrides)
        return data

    def test_home_page(self):
        response = self.client.get(reverse('jobs:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Водитель погрузчика')

    def test_low_vision_version_available_to_everyone(self):
        for url in (reverse('jobs:home'), reverse('accounts:login'), reverse('jobs:vacancy_list')):
            response = self.client.get(url)
            self.assertContains(response, 'data-a11y-toggle')
            self.assertContains(response, 'Версия для слабовидящих')
            self.assertContains(response, 'id="a11y-panel"')
            self.assertContains(response, "localStorage.getItem('a11y')")
            self.assertContains(response, 'js/a11y.js')
            for setting in ('size:150', 'scheme:bw', 'scheme:wb', 'scheme:blue', 'spacing:wide', 'images:off'):
                self.assertContains(response, f'data-a11y-set="{setting}"')
            self.assertContains(response, 'Обычная версия сайта')
            # Найдено при проверке доступности: ссылка-пропуск меню и кнопка «глаз» вне свёрнутого меню.
            html = response.content.decode()
            self.assertLess(html.index('class="skip-link" href="#main"'), html.index('<nav'))
            self.assertIn('id="main" tabindex="-1"', html)
            self.assertLess(html.index('data-a11y-toggle'), html.index('id="mainNav"'))

    def test_heading_levels_without_gaps(self):
        response = self.client.get(reverse('jobs:vacancy_list'))
        self.assertContains(response, '<h2 class="visually-hidden">Найденные вакансии</h2>', html=True)
        self.client.force_login(self.seeker)
        response = self.client.get(reverse('jobs:my_applications'))
        self.assertContains(response, '<h2 class="visually-hidden">Список откликов</h2>', html=True)

    def test_theme_applied_on_every_page_and_chosen_in_profile(self):
        for url in (reverse('jobs:home'), reverse('accounts:login')):
            response = self.client.get(url)
            self.assertNotContains(response, 'data-theme-toggle')
            self.assertContains(response, "setAttribute('data-bs-theme'")
            self.assertContains(response, 'js/theme.js')
        self.client.force_login(self.seeker)
        response = self.client.get(reverse('accounts:profile'))
        self.assertContains(response, 'data-theme-choice')
        for value in ('system', 'light', 'dark'):
            self.assertContains(response, f'value="{value}"')

    def test_home_shows_three_random_published_vacancies(self):
        for number in range(6):
            Vacancy.objects.create(
                category=self.category, title=f'Экспедитор {number}', company_name='ООО «Склад»',
                city='Казань', description='Доставка.', status=Vacancy.Status.PUBLISHED,
            )
        seen = set()
        for _ in range(15):
            featured = self.client.get(reverse('jobs:home')).context['featured']
            self.assertEqual(len(featured), 3)
            self.assertTrue(all(vacancy.is_published for vacancy in featured))
            seen.add(tuple(vacancy.pk for vacancy in featured))
        self.assertGreater(len(seen), 1)

    def test_home_featured_not_repeated_in_latest(self):
        response = self.client.get(reverse('jobs:home'))
        self.assertEqual([vacancy.pk for vacancy in response.context['featured']], [self.published.pk])
        self.assertNotIn(self.published, response.context['latest'])

    def test_list_shows_only_published(self):
        response = self.client.get(reverse('jobs:vacancy_list'))
        self.assertContains(response, 'Водитель погрузчика')
        self.assertNotContains(response, 'Кладовщик')

    def test_search_cyrillic_ignores_case(self):
        url = reverse('jobs:vacancy_list')
        self.assertContains(self.client.get(url, {'q': 'ВОДИТЕЛЬ'}), 'Водитель погрузчика')
        self.assertContains(self.client.get(url, {'city': 'казань'}), 'Водитель погрузчика')
        self.assertNotContains(self.client.get(url, {'q': 'повар'}), 'Водитель погрузчика')

    def test_salary_filter(self):
        url = reverse('jobs:vacancy_list')
        self.assertContains(self.client.get(url, {'salary': 50000}), 'Водитель погрузчика')
        self.assertNotContains(self.client.get(url, {'salary': 90000}), 'Водитель погрузчика')

    def test_hidden_vacancy_visible_only_to_owner(self):
        url = reverse('jobs:vacancy_detail', args=[self.hidden.slug])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.employer)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_apply_requires_login(self):
        response = self.client.get(reverse('jobs:vacancy_apply', args=[self.published.slug]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response['Location'])

    def test_apply_only_once(self):
        self.client.force_login(self.seeker)
        url = reverse('jobs:vacancy_apply', args=[self.published.slug])
        data = {'phone': '+7 900 000-00-00', 'cover_letter': 'Есть права категории B.'}
        self.client.post(url, data)
        self.client.post(url, data)
        self.assertEqual(Application.objects.filter(applicant=self.seeker).count(), 1)

    def test_apply_phone_prefilled_with_country_code(self):
        self.client.force_login(self.seeker)
        response = self.client.get(reverse('jobs:vacancy_apply', args=[self.published.slug]))
        self.assertContains(response, 'value="+7 "')
        self.assertContains(response, 'type="tel"')

    def test_phone_is_formatted(self):
        for raw in ('+7 999 888 77 66', '89998887766', '+7 (999) 888-77-66', '9998887766', '+7 89998887766'):
            self.assertEqual(format_ru_phone(raw), '+7 999 888 77 66', raw)
        for raw in ('+7 ', '+7 999 888', '123', '+7 999 888 77 66 55'):
            self.assertIsNone(format_ru_phone(raw), raw)

    def test_apply_saves_formatted_phone(self):
        self.client.force_login(self.seeker)
        url = reverse('jobs:vacancy_apply', args=[self.published.slug])
        response = self.client.post(url, {'phone': '+7 999 88', 'cover_letter': 'Есть права.'})
        self.assertContains(response, 'Введите номер полностью')
        self.client.post(url, {'phone': '8 (999) 888-77-66', 'cover_letter': 'Есть права.'})
        self.assertEqual(Application.objects.get().phone, '+7 999 888 77 66')

    def test_owner_cannot_apply(self):
        self.client.force_login(self.employer)
        self.client.post(
            reverse('jobs:vacancy_apply', args=[self.published.slug]),
            {'phone': '+7 900 000-00-00', 'cover_letter': 'Тест'},
        )
        self.assertFalse(Application.objects.exists())

    def test_applications_visible_only_to_owner(self):
        url = reverse('jobs:vacancy_applications', args=[self.published.slug])
        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.employer)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_create_vacancy_goes_to_moderation(self):
        self.client.force_login(self.employer)
        form = self.client.get(reverse('jobs:vacancy_create')).context['form']
        self.assertEqual(form.initial['company_name'], 'ООО «Склад»')
        response = self.client.post(reverse('jobs:vacancy_create'), self.vacancy_data())
        self.assertRedirects(response, reverse('jobs:my_vacancies'))
        vacancy = Vacancy.objects.get(title='Продавец-консультант')
        self.assertEqual(vacancy.owner, self.employer)
        self.assertEqual(vacancy.status, Vacancy.Status.MODERATION)

    def test_select_placeholder_in_russian(self):
        self.client.force_login(self.employer)
        response = self.client.get(reverse('jobs:vacancy_create'))
        self.assertContains(response, '— Выберите из списка —')
        self.assertNotContains(response, 'Select an option')

    def test_vacancy_contact_phone_is_formatted(self):
        self.client.force_login(self.employer)
        url = reverse('jobs:vacancy_create')
        response = self.client.get(url)
        self.assertContains(response, 'value="+7 "')
        self.assertContains(response, 'data-phone-mask')
        self.assertContains(response, 'js/phone.js')

        self.client.post(url, self.vacancy_data(contact_phone='8 (999) 888-77-66'))
        self.assertEqual(Vacancy.objects.get(title='Продавец-консультант').contact_phone, '+7 999 888 77 66')
        self.client.post(url, self.vacancy_data(title='Кассир', contact_phone='+7 '))
        self.assertEqual(Vacancy.objects.get(title='Кассир').contact_phone, '')
        response = self.client.post(url, self.vacancy_data(title='Грузчик', contact_phone='+7 999 88'))
        self.assertContains(response, 'Введите номер полностью')
        self.assertFalse(Vacancy.objects.filter(title='Грузчик').exists())

    def test_only_organizations_can_post(self):
        url = reverse('jobs:vacancy_create')
        response = self.client.get(url)
        self.assertRedirects(response, f'{reverse("accounts:login")}?next={url}')

        self.client.force_login(self.seeker)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Размещать вакансии могут только организации', status_code=403)
        self.client.post(url, self.vacancy_data())
        self.assertFalse(Vacancy.objects.filter(title='Продавец-консультант').exists())

    def test_post_tab_only_for_organizations(self):
        tab = f'<a class="nav-link" href="{reverse("jobs:vacancy_create")}">Разместить вакансию</a>'
        self.assertNotContains(self.client.get(reverse('jobs:home')), tab, html=True)
        self.client.force_login(self.seeker)
        response = self.client.get(reverse('jobs:home'))
        self.assertNotContains(response, tab, html=True)
        self.assertNotContains(response, 'Разместить вакансию')
        self.client.force_login(self.employer)
        self.assertContains(self.client.get(reverse('jobs:home')), tab, html=True)

    def test_edit_returns_to_moderation_and_is_owner_only(self):
        url = reverse('jobs:vacancy_update', args=[self.published.slug])
        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(url).status_code, 403)
        other = User.objects.create_user('other_org', 'org@example.com', PASSWORD)
        Profile.objects.create(user=other, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Другая»', inn='1234567894')
        self.client.force_login(other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.employer)
        self.client.post(url, self.vacancy_data(title='Водитель погрузчика, ночные смены'))
        self.published.refresh_from_db()
        self.assertEqual(self.published.status, Vacancy.Status.MODERATION)

    def test_salary_range_validation(self):
        form = VacancyForm(data=self.vacancy_data(salary_from='90000', salary_to='50000'))
        self.assertFalse(form.is_valid())
        self.assertIn('salary_to', form.errors)

    def test_archive_requires_post(self):
        self.client.force_login(self.employer)
        url = reverse('jobs:vacancy_archive', args=[self.published.slug])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.published.refresh_from_db()
        self.assertEqual(self.published.status, Vacancy.Status.ARCHIVED)


class JobMatchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        transport = Category.objects.create(title='Транспорт и водители')
        cls.it = Category.objects.create(title='Информационные технологии')

        def vacancy(title, category, **fields):
            fields.setdefault('city', 'Казань')
            return Vacancy.objects.create(
                category=category, title=title, company_name='ООО «Тест»',
                description='Описание', status=Vacancy.Status.PUBLISHED, **fields,
            )

        cls.driver = vacancy('Водитель автобуса', transport, salary_from=70000,
                             schedule=Vacancy.Schedule.SHIFTS)
        cls.senior = vacancy('Ведущий программист', cls.it, salary_from=200000,
                             experience=Vacancy.Experience.MORE_THAN_SIX)
        cls.remote = vacancy('Тестировщик', cls.it, city='Москва', salary_from=60000,
                             schedule=Vacancy.Schedule.REMOTE)
        cls.user = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD)

    def setUp(self):
        self.client.force_login(self.user)

    def get(self, **params):
        return self.client.get(reverse('jobs:job_match'), params)

    def test_requires_login(self):
        self.client.logout()
        url = reverse('jobs:job_match')
        response = self.client.get(url, {'interests': 'transport'})
        self.assertRedirects(response, f'{reverse("accounts:login")}?next={url}%3Finterests%3Dtransport')

    def test_questionnaire_shown_without_answers(self):
        response = self.client.get(reverse('jobs:job_match'))
        self.assertContains(response, 'Что вам нравится делать?')
        self.assertContains(response, 'Подобрать вакансии')
        self.assertIsNone(response.context['result'])

    def test_interest_picks_category_and_sorts_by_score(self):
        response = self.get(interests='transport', salary='65000', experience='none', city='')
        items = response.context['result'].items
        self.assertEqual(items[0].vacancy, self.driver)
        self.assertEqual(items[0].percent, 100)
        self.assertEqual(items[0].reasons, ['сфера', 'зарплата'])
        self.assertContains(response, 'Совпадение 100%')
        self.assertContains(response, 'Транспорт и водители')

    def test_experience_hides_vacancies_requiring_more(self):
        response = self.get(categories=self.it.slug, experience='1-3')
        vacancies = [item.vacancy for item in response.context['result'].items]
        self.assertNotIn(self.senior, vacancies)
        self.assertIn(self.remote, vacancies)

        response = self.get(categories=self.it.slug, experience='6+')
        vacancies = [item.vacancy for item in response.context['result'].items]
        self.assertIn(self.senior, vacancies)

    def test_city_filter_allows_remote_when_asked(self):
        response = self.get(interests='computer', city='казань', experience='none')
        self.assertEqual(response.context['result'].total, 0)
        self.assertContains(response, 'По вашим ответам вакансий пока нет')

        response = self.get(interests='computer', city='казань', remote_ok='on', experience='none')
        vacancies = [item.vacancy for item in response.context['result'].items]
        self.assertEqual(vacancies, [self.remote])

    def test_results_shown_as_swipe_cards_with_actions(self):
        response = self.get(interests='transport', experience='none')
        self.assertContains(response, 'data-card', count=1)
        self.assertContains(response, 'aria-live="polite"')
        self.assertContains(response, 'aria-label="Водитель автобуса, ООО «Тест», Казань, от 70')
        for text in ('✕ Пропустить', '♡ В избранное', 'Откликнуться', 'Вы просмотрели все вакансии'):
            self.assertContains(response, text)
        self.assertContains(response, reverse('jobs:vacancy_apply', args=[self.driver.slug]))
        self.assertContains(response, reverse('jobs:favorite_toggle', args=[self.driver.slug]))
        # «Изменить ответы» и «Пройти заново» — только в окне; оно закрывается кликом вне него.
        self.assertContains(response, 'data-edit-answers', count=1)
        self.assertContains(response, f'href="{reverse("jobs:job_match")}">Пройти заново', count=1)
        self.assertNotContains(response, 'data-bs-backdrop="static"')
        self.assertContains(response, '<section id="quiz-edit" hidden>', html=False)

    def test_favorite_state_on_cards(self):
        Favorite.objects.create(user=self.user, vacancy=self.driver)
        response = self.get(interests='transport', experience='none')
        self.assertContains(response, '♥ В избранном')

    def test_no_results_shows_answers_form_openly(self):
        response = self.get(interests='computer', city='казань', experience='none')
        self.assertContains(response, 'По вашим ответам вакансий пока нет')
        self.assertContains(response, '<section id="quiz-edit">', html=False)

    def test_without_criteria_shows_all_suitable(self):
        response = self.get(experience='none', city='')
        result = response.context['result']
        self.assertEqual(result.total, 2)
        self.assertIsNone(result.items[0].percent)

    def test_invalid_salary_shows_form_with_error(self):
        response = self.get(salary='-5')
        self.assertIsNone(response.context['result'])
        self.assertContains(response, 'invalid-feedback')

    def test_link_in_menu(self):
        response = self.client.get(reverse('jobs:home'))
        self.assertContains(response, reverse('jobs:job_match'))


class ResumeNotificationsStatsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = User.objects.create_user('org', 'org@example.com', PASSWORD, first_name='Ольга')
        Profile.objects.create(user=cls.org, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Склад»', inn='1234567894')
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD, first_name='Иван')
        cls.category = Category.objects.create(title='Склад и логистика')
        cls.vacancy = Vacancy.objects.create(
            owner=cls.org, category=cls.category, title='Кладовщик', company_name='ООО «Склад»',
            city='Самара', description='Приёмка товара.', status=Vacancy.Status.PUBLISHED,
        )

    def resume_data(self, **overrides):
        data = {
            'position': 'Кладовщик', 'category': self.category.pk, 'city': 'Самара',
            'salary_expected': '55000', 'experience': '1-3', 'phone': '8 (999) 888-77-66',
            'skills': 'Учёт в 1С', 'work_history': 'ООО «Ромашка», 2022–2025, кладовщик',
            'education': 'Колледж', 'about': '',
        }
        data.update(overrides)
        return data

    def apply(self, **data):
        return self.client.post(reverse('jobs:vacancy_apply', args=[self.vacancy.slug]), data)

    def test_resume_create_and_edit(self):
        from .models import Resume

        self.client.force_login(self.seeker)
        self.assertContains(self.client.get(reverse('jobs:resume')), 'Моё резюме')
        response = self.client.post(reverse('jobs:resume'), self.resume_data())
        self.assertRedirects(response, reverse('jobs:resume'))
        resume = Resume.objects.get(user=self.seeker)
        self.assertEqual(resume.phone, '+7 999 888 77 66')
        self.client.post(reverse('jobs:resume'), self.resume_data(position='Старший кладовщик'))
        self.assertEqual(Resume.objects.get(user=self.seeker).position, 'Старший кладовщик')
        self.assertContains(self.client.get(reverse('accounts:profile')), '«Старший кладовщик»')

    def test_resume_pause_hides_it_from_employers(self):
        from .models import Resume

        resume = Resume.objects.create(user=self.seeker, position='Кладовщик', city='Самара')
        Application.objects.create(vacancy=self.vacancy, applicant=self.seeker, phone='+7 999 888 77 66', resume=resume)
        self.client.force_login(self.seeker)
        self.client.post(reverse('jobs:resume_toggle'))
        resume.refresh_from_db()
        self.assertFalse(resume.is_active)
        self.assertContains(self.client.get(reverse('accounts:profile')), 'Приостановлено')

        other = Vacancy.objects.create(
            owner=self.org, category=self.category, title='Грузчик', company_name='ООО «Склад»',
            city='Самара', description='Погрузка.', status=Vacancy.Status.PUBLISHED,
        )
        response = self.client.get(reverse('jobs:vacancy_apply', args=[other.slug]))
        self.assertNotIn('attach_resume', response.context['form'].fields)
        self.assertContains(response, 'резюме приостановлено')

        self.client.force_login(self.org)
        response = self.client.get(reverse('jobs:vacancy_applications', args=[self.vacancy.slug]))
        self.assertContains(response, 'соискатель сейчас не ищет работу')
        self.assertNotContains(response, 'Резюме: Кладовщик')

        self.client.force_login(self.seeker)
        self.client.post(reverse('jobs:resume_toggle'))
        resume.refresh_from_db()
        self.assertTrue(resume.is_active)
        self.assertEqual(self.client.get(reverse('jobs:resume_toggle')).status_code, 405)

    def test_organization_has_no_resume(self):
        self.client.force_login(self.org)
        self.assertRedirects(self.client.get(reverse('jobs:resume')), reverse('accounts:profile'))

    def test_apply_with_resume_without_letter(self):
        from .models import Resume

        resume = Resume.objects.create(user=self.seeker, position='Кладовщик', city='Самара', phone='+7 999 888 77 66')
        self.client.force_login(self.seeker)
        form = self.client.get(reverse('jobs:vacancy_apply', args=[self.vacancy.slug])).context['form']
        self.assertEqual(form.fields['phone'].initial, '+7 999 888 77 66')
        self.apply(phone='+7 999 888 77 66', attach_resume='on', cover_letter='')
        application = Application.objects.get()
        self.assertEqual(application.resume, resume)

        self.client.force_login(self.org)
        response = self.client.get(reverse('jobs:vacancy_applications', args=[self.vacancy.slug]))
        self.assertContains(response, 'Резюме: Кладовщик')

    def test_apply_needs_letter_or_resume(self):
        self.client.force_login(self.seeker)
        response = self.apply(phone='+7 999 888 77 66', cover_letter='')
        self.assertContains(response, 'Напишите сопроводительное письмо или приложите резюме.')
        self.assertContains(response, 'Заполните его')
        self.assertFalse(Application.objects.exists())
        self.apply(phone='+7 999 888 77 66', cover_letter='Работал на складе.')
        self.assertIsNone(Application.objects.get().resume)

    def test_notifications_for_both_sides(self):
        from django.core import mail

        from .models import Notification

        self.client.force_login(self.seeker)
        self.apply(phone='+7 999 888 77 66', cover_letter='Готов выйти завтра.')
        org_note = Notification.objects.get(user=self.org)
        self.assertIn('Новый отклик на вакансию «Кладовщик» от Иван', org_note.text)
        self.assertEqual(mail.outbox[-1].to, ['org@example.com'])

        self.client.force_login(self.org)
        self.assertContains(self.client.get(reverse('jobs:home')), 'непрочитанных: 1')
        self.client.get(reverse('jobs:vacancy_applications', args=[self.vacancy.slug]))
        viewed = Notification.objects.get(user=self.seeker)
        self.assertIn('просмотрел', viewed.text)
        self.assertEqual(len(mail.outbox), 1)  # о просмотре — только на сайте

        application = Application.objects.get()
        self.client.post(application.get_status_url(), {'status': 'invited'})
        self.assertTrue(Notification.objects.filter(user=self.seeker, text__contains='пригласили').exists())
        self.assertEqual(mail.outbox[-1].to, ['seeker@example.com'])
        self.assertIn('пригласили', mail.outbox[-1].subject)

        self.client.force_login(self.seeker)
        response = self.client.get(reverse('jobs:notifications'))
        self.assertContains(response, 'Новое', count=2)
        self.assertFalse(Notification.objects.filter(user=self.seeker, is_read=False).exists())

    def test_delete_notifications(self):
        from .models import Notification

        mine = [Notification.objects.create(user=self.seeker, text=f'Уведомление {i}') for i in range(3)]
        foreign = Notification.objects.create(user=self.org, text='Чужое')
        self.client.force_login(self.seeker)
        self.assertContains(self.client.get(reverse('jobs:notifications')), 'Удалить все')

        url = reverse('jobs:notification_delete')
        response = self.client.post(url, {'notification': mine[0].pk})
        self.assertRedirects(response, reverse('jobs:notifications'))
        self.assertFalse(Notification.objects.filter(pk=mine[0].pk).exists())
        self.assertEqual(self.client.post(url, {'notification': foreign.pk}).status_code, 404)
        self.assertEqual(self.client.post(url, {'notification': 'abc'}).status_code, 404)
        self.assertEqual(self.client.get(url, {'notification': mine[1].pk}).status_code, 405)

        self.client.post(reverse('jobs:notifications_clear'))
        self.assertFalse(Notification.objects.filter(user=self.seeker).exists())
        self.assertTrue(Notification.objects.filter(pk=foreign.pk).exists())
        self.assertContains(self.client.get(reverse('jobs:notifications')), 'Уведомлений пока нет')

    def test_moderation_notifies_organization(self):
        from .models import Notification

        admin_user = User.objects.create_superuser('admin', 'admin@example.com', PASSWORD)
        draft = Vacancy.objects.create(
            owner=self.org, category=self.category, title='Грузчик', company_name='ООО «Склад»',
            city='Самара', description='Погрузка.',
        )
        self.client.force_login(admin_user)
        self.client.post(reverse('admin:jobs_vacancy_changelist'), {
            'action': 'publish', '_selected_action': [draft.pk],
        })
        self.assertTrue(Notification.objects.filter(user=self.org, text__contains='«Грузчик» прошла проверку').exists())

    def test_views_counted_once_per_session_not_for_owner(self):
        url = self.vacancy.get_absolute_url()
        self.client.get(url)
        self.client.get(url)
        self.client.force_login(self.org)
        self.client.get(url)
        self.vacancy.refresh_from_db()
        self.assertEqual(self.vacancy.views_count, 1)

    def test_stats_page(self):
        Favorite.objects.create(user=self.seeker, vacancy=self.vacancy)
        Application.objects.create(vacancy=self.vacancy, applicant=self.seeker, phone='+7 999 888 77 66',
                                   cover_letter='Да', status=Application.Status.INVITED)
        Vacancy.objects.filter(pk=self.vacancy.pk).update(views_count=4)
        self.client.force_login(self.org)
        response = self.client.get(reverse('jobs:stats'))
        totals = response.context['stats']['totals']
        self.assertEqual((totals['views'], totals['favorites'], totals['applications'], totals['invited']), (4, 1, 1, 1))
        self.assertEqual(totals['conversion'], 25)
        self.assertEqual(response.context['stats']['days_total'], 1)
        self.assertContains(response, 'Отклики за последние 30 дней')

        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(reverse('jobs:stats')).status_code, 403)


class ApplicationChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = User.objects.create_user('org', 'org@example.com', PASSWORD)
        Profile.objects.create(user=cls.org, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Склад»', inn='1234567894')
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD, first_name='Иван')
        cls.stranger = User.objects.create_user('stranger', 'stranger@example.com', PASSWORD)
        category = Category.objects.create(title='Склад и логистика')
        cls.vacancy = Vacancy.objects.create(
            owner=cls.org, category=category, title='Кладовщик', company_name='ООО «Склад»',
            city='Самара', description='Приёмка товара.', status=Vacancy.Status.PUBLISHED,
        )
        cls.application = Application.objects.create(
            vacancy=cls.vacancy, applicant=cls.seeker, phone='+7 999 888 77 66', cover_letter='Работал на складе.',
        )
        cls.url = cls.application.get_chat_url()

    def test_only_participants_have_access(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {'text': 'Привет'}).status_code, 404)
        for user in (self.seeker, self.org):
            self.client.force_login(user)
            response = self.client.get(self.url)
            self.assertContains(response, 'Работал на складе.')

    def test_conversation_with_notifications_and_read_marks(self):
        from django.core import mail

        from .models import Message, Notification

        self.client.force_login(self.seeker)
        response = self.client.post(self.url, {'text': '  Когда можно выйти на собеседование?  '})
        message = Message.objects.get()
        self.assertRedirects(response, f'{self.url}#m{message.pk}')
        self.assertEqual(message.text, 'Когда можно выйти на собеседование?')
        self.assertTrue(Notification.objects.filter(
            user=self.org, text='Новое сообщение по вакансии «Кладовщик» от Иван').exists())
        self.assertEqual(mail.outbox[-1].to, ['org@example.com'])

        self.client.force_login(self.org)
        listing = self.client.get(reverse('jobs:vacancy_applications', args=[self.vacancy.slug]))
        self.assertContains(listing, 'Переписка: 1 новое')
        self.client.get(self.url)
        self.assertTrue(Message.objects.get().is_read)
        self.client.post(self.url, {'text': 'Приходите завтра в 10:00.'})
        self.assertTrue(Notification.objects.filter(
            user=self.seeker, text='Новое сообщение по вакансии «Кладовщик» от ООО «Склад»').exists())

        self.client.force_login(self.seeker)
        listing = self.client.get(reverse('jobs:my_applications'))
        self.assertContains(listing, 'Переписка: 1 новое')
        response = self.client.get(self.url)
        self.assertContains(response, 'Приходите завтра в 10:00.')
        self.assertContains(response, '· прочитано')

    def test_conversations_list_and_menu_counter(self):
        from .models import Message

        other_vacancy = Vacancy.objects.create(
            owner=self.org, category=self.vacancy.category, title='Грузчик', company_name='ООО «Склад»',
            city='Самара', description='Погрузка.', status=Vacancy.Status.PUBLISHED,
        )
        Application.objects.create(vacancy=other_vacancy, applicant=self.seeker, phone='+7 999 888 77 66',
                                   cover_letter='Готов.')
        Message.objects.create(application=self.application, author=self.org, text='Приходите в четверг.')

        self.client.force_login(self.seeker)
        response = self.client.get(reverse('jobs:conversations'))
        items = list(response.context['conversations'])
        self.assertEqual(items[0], self.application)  # свежая переписка сверху
        self.assertEqual(items[0].unread_count, 1)
        self.assertEqual(items[0].last_text, 'Приходите в четверг.')
        self.assertContains(response, 'Сообщений пока нет')
        self.assertContains(response, 'Работодатель: <strong>ООО «Склад»</strong>', html=False)
        self.assertContains(response, 'Самара')
        self.assertContains(response, 'Новый')
        self.assertContains(response, 'непрочитанных: 1')
        self.assertContains(response, reverse('jobs:conversations'))

        self.client.get(self.url)
        self.assertNotContains(self.client.get(reverse('jobs:home')), 'непрочитанных: 1')

        self.client.force_login(self.org)
        response = self.client.get(reverse('jobs:conversations'))
        self.assertEqual(len(response.context['conversations']), 2)
        self.assertContains(response, 'Соискатель: <strong>Иван</strong>', count=2, html=False)
        self.client.force_login(self.stranger)
        self.assertContains(self.client.get(reverse('jobs:conversations')), 'Переписок пока нет')

    def test_empty_message_rejected(self):
        self.client.force_login(self.seeker)
        response = self.client.post(self.url, {'text': '   '})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.application.messages.exists())


class ReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = User.objects.create_user('org', 'org@example.com', PASSWORD)
        Profile.objects.create(user=cls.org, account_type=Profile.AccountType.ORGANIZATION,
                               organization_name='ООО «Склад»', inn='1234567894')
        cls.seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD, first_name='Иван')
        cls.stranger = User.objects.create_user('stranger', 'stranger@example.com', PASSWORD)
        category = Category.objects.create(title='Склад и логистика')
        cls.vacancy = Vacancy.objects.create(
            owner=cls.org, category=category, title='Кладовщик', company_name='ООО «Склад»',
            city='Самара', description='Приёмка товара.', status=Vacancy.Status.PUBLISHED,
        )
        cls.application = Application.objects.create(
            vacancy=cls.vacancy, applicant=cls.seeker, phone='+7 999 888 77 66', cover_letter='Опыт есть.',
        )
        cls.reviews_url = reverse('jobs:employer_reviews', args=[cls.org.profile.slug])
        cls.edit_url = reverse('jobs:review_edit', args=[cls.org.profile.slug])

    def review_data(self, **overrides):
        data = {'rating': '4', 'text': 'Собеседование прошло быстро, условия совпали с вакансией.'}
        data.update(overrides)
        return data

    def invite(self):
        Application.objects.filter(pk=self.application.pk).update(status=Application.Status.INVITED)

    def test_only_invited_seekers_can_review(self):
        from .models import Review

        self.client.force_login(self.seeker)
        self.assertRedirects(self.client.post(self.edit_url, self.review_data()), self.reviews_url)
        self.assertNotContains(self.client.get(self.reviews_url), 'Оставить отзыв')
        self.assertNotContains(self.client.get(reverse('jobs:my_applications')), 'Оставить отзыв о работодателе')
        self.client.force_login(self.stranger)
        self.client.post(self.edit_url, self.review_data())
        self.assertFalse(Review.objects.exists())

        self.invite()
        self.client.force_login(self.seeker)
        self.assertContains(self.client.get(reverse('jobs:my_applications')), 'Оставить отзыв о работодателе')
        self.assertContains(self.client.get(self.reviews_url), 'Оставить отзыв')
        response = self.client.post(self.edit_url, self.review_data(text='коротко'))
        self.assertContains(response, 'от 20 символов')
        self.client.post(self.edit_url, self.review_data())
        review = Review.objects.get()
        self.assertEqual((review.author, review.organization, review.rating), (self.seeker, self.org, 4))

    def test_review_shown_notified_edited_deleted(self):
        from .models import Notification, Review

        self.invite()
        self.client.force_login(self.seeker)
        self.client.post(self.edit_url, self.review_data(rating='5'))
        self.assertTrue(Notification.objects.filter(user=self.org, text__startswith='Новый отзыв').exists())

        response = self.client.get(self.vacancy.get_absolute_url())
        self.assertContains(response, 'Отзывы о работодателе')
        self.assertContains(response, 'aria-label="Средняя оценка 5 из 5"')
        self.assertContains(response, 'Собеседование прошло быстро')

        self.client.post(self.edit_url, self.review_data(rating='3'))
        self.assertEqual(Review.objects.get().rating, 3)
        self.assertEqual(Review.objects.count(), 1)
        self.assertContains(self.client.get(reverse('jobs:my_applications')), 'Изменить отзыв')

        self.client.post(reverse('jobs:review_delete', args=[self.org.profile.slug]))
        self.assertFalse(Review.objects.exists())

    def test_organization_replies_once_notifies_author(self):
        from .models import Notification, Review

        review = Review.objects.create(organization=self.org, author=self.seeker, rating=2, text='Долго не отвечали на отклик.')
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self.reviews_url, {'review': review.pk, 'reply': 'Нет'}).status_code, 404)

        self.client.force_login(self.org)
        self.assertContains(self.client.get(self.reviews_url), 'Ответить на отзыв')
        self.client.post(self.reviews_url, {'review': review.pk, 'reply': 'Спасибо, ускорим ответы.'})
        review.refresh_from_db()
        self.assertEqual(review.reply, 'Спасибо, ускорим ответы.')
        self.assertTrue(Notification.objects.filter(user=self.seeker, text__contains='ответила на ваш отзыв').exists())
        self.client.post(self.reviews_url, {'review': review.pk, 'reply': 'Уточнение.'})
        self.assertEqual(Notification.objects.filter(user=self.seeker, text__contains='ответила').count(), 1)

    def test_hidden_review_not_shown_or_counted(self):
        from .models import Review
        from .reviews import rating_summary

        Review.objects.create(organization=self.org, author=self.seeker, rating=1, text='Грубый отзыв, скрыт модератором.', is_hidden=True)
        Review.objects.create(organization=self.org, author=self.stranger, rating=4, text='Нормальный работодатель, всё честно.')
        self.assertEqual(rating_summary(self.org), {'average': 4.0, 'count': 1, 'stars': 4})
        response = self.client.get(self.reviews_url)
        self.assertNotContains(response, 'Грубый отзыв')
        self.assertContains(response, 'Нормальный работодатель')

    def test_rating_has_no_blank_choice(self):
        self.invite()
        self.client.force_login(self.seeker)
        form = self.client.get(self.edit_url).context['form']
        self.assertEqual([value for value, _ in form.fields['rating'].choices], [5, 4, 3, 2, 1])
        response = self.client.post(self.edit_url, self.review_data(rating=''))
        self.assertContains(response, 'Поставьте оценку от 1 до 5.')

    def test_reviews_page_only_for_organizations(self):
        self.assertEqual(self.client.get(reverse('jobs:employer_reviews', args=[self.seeker.username])).status_code, 404)


class DemoVacanciesCommandTests(TestCase):
    def test_creates_repeatably_and_clears(self):
        from io import StringIO

        from django.core.management import call_command

        from .management.commands.demo_vacancies import DEMO_VACANCIES

        call_command('demo_vacancies', stdout=StringIO())
        call_command('demo_vacancies', stdout=StringIO())
        self.assertEqual(Vacancy.objects.published().count(), len(DEMO_VACANCIES))
        self.assertFalse(User.objects.get(username='demo_employer').has_usable_password())

        call_command('demo_vacancies', '--clear', stdout=StringIO())
        self.assertFalse(Vacancy.objects.exists())
        self.assertFalse(User.objects.filter(username='demo_employer').exists())


class FavoriteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD)
        cls.other = User.objects.create_user('other', 'other@example.com', PASSWORD)
        trade = Category.objects.create(title='Розничная торговля')
        food = Category.objects.create(title='Общепит и гостиницы')

        def vacancy(title, category, **fields):
            fields.setdefault('city', 'Казань')
            fields.setdefault('status', Vacancy.Status.PUBLISHED)
            return Vacancy.objects.create(
                category=category, title=title, company_name='ООО «Тест»', description='Описание', **fields,
            )

        cls.cashier = vacancy('Кассир', trade, salary_from=45000, schedule=Vacancy.Schedule.SHIFTS)
        cls.seller = vacancy('Продавец', trade, salary_from=50000, salary_to=70000, schedule=Vacancy.Schedule.SHIFTS,
                             experience=Vacancy.Experience.ONE_TO_THREE)
        cls.cook = vacancy('Повар', food, city='Самара', schedule=Vacancy.Schedule.FULL_DAY)
        cls.hidden = vacancy('Мерчандайзер', trade, status=Vacancy.Status.MODERATION)

    def setUp(self):
        self.client.force_login(self.user)

    def toggle(self, vacancy, **data):
        return self.client.post(reverse('jobs:favorite_toggle', args=[vacancy.slug]), data)

    def test_toggle_adds_and_removes(self):
        response = self.toggle(self.cashier, next=reverse('jobs:vacancy_list'))
        self.assertRedirects(response, reverse('jobs:vacancy_list'))
        self.assertTrue(Favorite.objects.filter(user=self.user, vacancy=self.cashier).exists())
        self.assertContains(self.client.get(self.cashier.get_absolute_url()), '♥ В избранном')
        self.toggle(self.cashier)
        self.assertFalse(Favorite.objects.exists())

    def test_add_via_json_is_idempotent(self):
        url = reverse('jobs:favorite_toggle', args=[self.cashier.slug])
        for _ in range(2):
            response = self.client.post(url, {'action': 'add'}, headers={'Accept': 'application/json'})
            self.assertEqual(response.json(), {'favorite': True, 'count': 1})
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 1)
        response = self.client.post(url, headers={'Accept': 'application/json'})
        self.assertEqual(response.json(), {'favorite': False, 'count': 0})

    def test_toggle_rejects_foreign_redirect_and_hidden_vacancy(self):
        response = self.toggle(self.cashier, next='https://evil.example.com/')
        self.assertRedirects(response, self.cashier.get_absolute_url())
        self.assertEqual(self.toggle(self.hidden).status_code, 404)
        self.assertEqual(self.client.get(reverse('jobs:favorite_toggle', args=[self.cashier.slug])).status_code, 405)

    def test_anonymous_sees_login_link(self):
        self.client.logout()
        response = self.client.get(self.cashier.get_absolute_url())
        self.assertContains(response, '♡ В избранное')
        self.assertContains(response, reverse('accounts:login'))
        self.assertEqual(self.client.get(reverse('jobs:favorites')).status_code, 302)

    def test_favorites_page_is_personal(self):
        Favorite.objects.create(user=self.other, vacancy=self.cook)
        Favorite.objects.create(user=self.user, vacancy=self.cashier)
        response = self.client.get(reverse('jobs:favorites'))
        self.assertContains(response, 'Кассир')
        self.assertNotContains(response, 'Повар')

    def test_remove_one_and_several(self):
        for vacancy in (self.cashier, self.seller, self.cook):
            Favorite.objects.create(user=self.user, vacancy=vacancy)
        Favorite.objects.create(user=self.other, vacancy=self.cashier)
        url = reverse('jobs:favorites_remove')

        response = self.client.post(url, {'vacancy': self.cashier.slug})
        self.assertRedirects(response, reverse('jobs:favorites'))
        self.assertFalse(Favorite.objects.filter(user=self.user, vacancy=self.cashier).exists())
        self.assertTrue(Favorite.objects.filter(user=self.other, vacancy=self.cashier).exists())

        self.client.post(url, {'vacancy': [self.seller.slug, self.cook.slug, 'no-such-vacancy']})
        self.assertFalse(self.user.favorites.exists())
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_favorites_page_has_remove_buttons(self):
        for vacancy in (self.cashier, self.seller):
            Favorite.objects.create(user=self.user, vacancy=vacancy)
        response = self.client.get(reverse('jobs:favorites'))
        self.assertContains(response, '✕ Удалить из избранного', count=2)
        self.assertContains(response, 'Удалить отмеченные')
        self.assertNotContains(response, '♥ В избранном')
        # «Выделить все» включает static/js/favorites.js; без JS кнопка скрыта.
        self.assertContains(response, 'data-select-all aria-pressed="false" hidden>Выделить все</button>')
        self.assertContains(response, 'js/favorites.js')

    def test_select_all_compares_first_six_with_notice(self):
        for index in range(8):
            vacancy = Vacancy.objects.create(
                category=self.cook.category, title=f'Официант {index}', company_name='ООО «Тест»',
                city='Казань', description='Описание', status=Vacancy.Status.PUBLISHED,
            )
            Favorite.objects.create(user=self.user, vacancy=vacancy)
        slugs = list(self.user.favorites.values_list('vacancy__slug', flat=True))
        response = self.client.get(reverse('jobs:favorites_compare'), {'vacancy': slugs})
        self.assertEqual(len(response.context['comparison'].vacancies), MAX_COMPARED)
        self.assertContains(response, f'Отмечено 8, а в одну таблицу помещается {MAX_COMPARED}')
        # Удалить все — те же отмеченные, но кнопкой «Удалить отмеченные».
        self.client.post(reverse('jobs:favorites_remove'), {'vacancy': slugs})
        self.assertFalse(self.user.favorites.exists())

    def test_compare_post_redirects_to_get(self):
        url = reverse('jobs:favorites_compare')
        response = self.client.post(url, {'vacancy': [self.cashier.slug, self.seller.slug]})
        self.assertRedirects(
            response, f'{url}?vacancy={self.cashier.slug}&vacancy={self.seller.slug}', fetch_redirect_response=False,
        )

    def test_compare_needs_two_vacancies(self):
        Favorite.objects.create(user=self.user, vacancy=self.cashier)
        response = self.client.get(reverse('jobs:favorites_compare'))
        self.assertRedirects(response, reverse('jobs:favorites'))

    def test_compare_page_and_selection(self):
        for vacancy in (self.cashier, self.seller, self.cook):
            Favorite.objects.create(user=self.user, vacancy=vacancy)
        response = self.client.get(reverse('jobs:favorites_compare'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Сравнительная таблица')
        self.assertContains(response, 'Чаще всего вам нравится сфера «Розничная торговля»: 2 из 3.')

        url = reverse('jobs:favorites_compare')
        response = self.client.get(url, {'vacancy': [self.cashier.slug, self.cook.slug, 'no-such-vacancy']})
        self.assertEqual(len(response.context['comparison'].vacancies), 2)
        response = self.client.get(url, {'vacancy': [self.cashier.slug, self.hidden.slug]})
        self.assertRedirects(response, reverse('jobs:favorites'))

    def test_analysis(self):
        comparison = compare_vacancies([self.cashier, self.seller, self.cook])
        self.assertEqual(comparison.best.vacancy, self.seller)
        self.assertIn('самая высокая зарплата', comparison.best.reasons)
        salary_row = comparison.rows[0]
        self.assertEqual([cell.best for cell in salary_row.cells], [False, True, False])
        category_row = comparison.rows[1]
        self.assertEqual([cell.common for cell in category_row.cells], [True, True, False])
        self.assertIn('Зарплата в выбранных вакансиях — от 45 000 ₽ до 60 000 ₽, в среднем 52 000 ₽. '
                      'Ещё в 1 из 3 зарплата не указана: уточните её у работодателя.', comparison.insights)
        self.assertIn('categories=', comparison.similar_url)
        self.assertIn('schedule=shifts', comparison.similar_url)
        self.assertIn('experience=1-3', comparison.similar_url)
        self.assertNotIn('city=', comparison.similar_url)
