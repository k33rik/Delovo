from django.test import TestCase
from django.urls import reverse

from .models import Category, Vacancy, build_search_index


class WordStartSearchTests(TestCase):
    """Поиск по началу слова: «водитель» находит «водителя», но не «руководителя»."""

    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(title='Разное')
        for title, description in [
            ('Водитель погрузчика', 'Работа на складе.'),
            ('Руководитель отдела продаж', 'Управление командой.'),
            ('Продавец-консультант', 'Знание 1С приветствуется.'),
            ('Ёлочный декоратор', 'Сезонная работа.'),
        ]:
            Vacancy.objects.create(
                category=category, title=title, company_name='ООО «Тест»', city='Самара',
                description=description, status=Vacancy.Status.PUBLISHED,
            )

    def search(self, query):
        response = self.client.get(reverse('jobs:vacancy_list'), {'q': query})
        return sorted(vacancy.title for vacancy in response.context['page_obj'])

    def test_index_has_words_without_punctuation(self):
        self.assertEqual(build_search_index('Продавец-консультант', '«Ёлка», 1С'), ' продавец консультант елка 1с')

    def test_word_start_not_middle(self):
        self.assertEqual(self.search('водитель'), ['Водитель погрузчика'])
        self.assertEqual(self.search('водител'), ['Водитель погрузчика'])
        self.assertEqual(self.search('руководитель'), ['Руководитель отдела продаж'])
        self.assertEqual(self.search('дитель'), [])

    def test_hyphen_case_yo_and_digits(self):
        self.assertEqual(self.search('консультант'), ['Продавец-консультант'])
        self.assertEqual(self.search('Продавец-консультант'), ['Продавец-консультант'])
        self.assertEqual(self.search('ЕЛОЧНЫЙ'), ['Ёлочный декоратор'])
        self.assertEqual(self.search('1с'), ['Продавец-консультант'])

    def test_all_words_must_match(self):
        self.assertEqual(self.search('водитель склад'), ['Водитель погрузчика'])
        self.assertEqual(self.search('водитель продаж'), [])
