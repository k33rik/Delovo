from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from accounts.models import Profile, validate_inn

from .models import Category, Vacancy
from .seed_data import CATEGORIES


class SeedVacanciesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('loaddata', 'categories', verbosity=0)
        cls.own = Vacancy.objects.create(
            category=Category.objects.first(), title='Своя вакансия', company_name='Своя',
            city='Самара', description='Текст', status=Vacancy.Status.PUBLISHED,
        )

    def seed(self, *args):
        call_command('seed_vacancies', *args, stdout=StringIO())

    def seeded(self):
        return Vacancy.objects.filter(owner__username__startswith='seed-')

    def test_fills_every_category_with_published_vacancies(self):
        self.seed('--count', str(len(CATEGORIES)), '--seed', '1')
        vacancies = self.seeded()
        self.assertEqual(vacancies.count(), len(CATEGORIES))
        self.assertEqual(vacancies.values('category').distinct().count(), len(CATEGORIES))
        self.assertFalse(vacancies.exclude(status=Vacancy.Status.PUBLISHED).exists())
        vacancy = vacancies.first()
        self.assertIn('Обязанности:', vacancy.description)
        self.assertIn('Условия:', vacancy.description)
        self.assertEqual(vacancy.company_name, vacancy.owner.profile.organization_name)

    def test_organizations_are_fake_and_valid(self):
        self.seed('--count', '30', '--seed', '2')
        for profile in Profile.objects.filter(user__username__startswith='seed-').select_related('user'):
            self.assertTrue(profile.is_organization)
            self.assertTrue(profile.slug)
            validate_inn(profile.inn)  # контрольная цифра верная
            self.assertFalse(profile.user.has_usable_password())
            self.assertTrue(profile.user.email.endswith('@example.com'))

    def test_running_again_adds_more_without_duplicating_organizations(self):
        self.seed('--count', '40', '--seed', '3')
        organizations = User.objects.filter(username__startswith='seed-').count()
        self.seed('--count', '20', '--seed', '4')
        self.assertEqual(self.seeded().count(), 60)
        self.assertEqual(User.objects.filter(username__startswith='seed-').count(), organizations)
        self.assertEqual(Vacancy.objects.values('slug').distinct().count(), Vacancy.objects.count())

    def test_clear_removes_only_seeded(self):
        self.seed('--count', '10', '--seed', '5')
        self.seed('--clear')
        self.assertFalse(self.seeded().exists())
        self.assertFalse(User.objects.filter(username__startswith='seed-').exists())
        self.assertTrue(Vacancy.objects.filter(pk=self.own.pk).exists())

    def test_vacancies_show_on_site(self):
        self.seed('--count', '25', '--seed', '6')
        response = self.client.get('/vacancies/')
        self.assertEqual(response.context['page_obj'].paginator.count, 26)
        vacancy = self.seeded().first()
        self.assertContains(self.client.get(vacancy.get_absolute_url()), vacancy.title)
        self.assertContains(self.client.get(vacancy.employer_url), vacancy.company_name)
