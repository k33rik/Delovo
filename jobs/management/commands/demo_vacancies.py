from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Profile
from jobs.models import Category, Vacancy

DEMO_USERNAME = 'demo_employer'
DEMO_INN = '1234567894'  # вымышленный, но проходит проверку контрольной цифры

# Вымышленные работодатели и вакансии для знакомства с сайтом.
DEMO_VACANCIES = [
    {
        'title': 'Продавец-консультант', 'category': 'Розничная торговля',
        'company_name': 'Магазин бытовой техники «Электрон»', 'city': 'Казань',
        'salary_from': 50000, 'salary_to': 70000,
        'employment': 'full', 'schedule': 'shifts', 'experience': '1-3',
        'description': 'Обязанности:\n• консультировать покупателей\n• выкладывать товар\n• оформлять продажи\n\n'
                       'Требования:\n• опыт продаж от года\n• вежливость\n\n'
                       'Условия:\n• график 2/2 по 12 часов\n• оформление по ТК РФ\n• скидка на технику',
    },
    {
        'title': 'Кассир', 'category': 'Розничная торговля',
        'company_name': 'Сеть магазинов «У дома»', 'city': 'Казань',
        'salary_from': 45000, 'salary_to': None,
        'employment': 'full', 'schedule': 'shifts', 'experience': 'none',
        'description': 'Обязанности:\n• работа на кассе\n• помощь покупателям\n\n'
                       'Требования:\n• опыт не нужен, всему научим\n\n'
                       'Условия:\n• смены 2/2\n• бесплатное питание\n• выплаты два раза в месяц',
    },
    {
        'title': 'Бариста', 'category': 'Общепит и гостиницы',
        'company_name': 'Кофейня «Зерно»', 'city': 'Казань',
        'salary_from': 40000, 'salary_to': 55000,
        'employment': 'part', 'schedule': 'shifts', 'experience': 'none',
        'description': 'Обязанности:\n• готовить кофе и напитки\n• обслуживать гостей\n\n'
                       'Требования:\n• желание учиться, опыт не обязателен\n\n'
                       'Условия:\n• обучение за счёт кофейни\n• чаевые\n• удобные смены для студентов',
    },
    {
        'title': 'Водитель категории C', 'category': 'Транспорт и водители',
        'company_name': 'ООО «ГрузЛайн»', 'city': 'Самара',
        'salary_from': 80000, 'salary_to': 110000,
        'employment': 'full', 'schedule': 'full_day', 'experience': '3-6',
        'description': 'Обязанности:\n• доставка грузов по городу и области\n• контроль состояния автомобиля\n\n'
                       'Требования:\n• права категории C\n• стаж от 3 лет\n\n'
                       'Условия:\n• новый автопарк\n• топливо и ремонт за счёт компании',
    },
    {
        'title': 'Кладовщик', 'category': 'Склад и логистика',
        'company_name': 'Логистический центр «Восток»', 'city': 'Самара',
        'salary_from': 55000, 'salary_to': 65000,
        'employment': 'full', 'schedule': 'shifts', 'experience': 'none',
        'description': 'Обязанности:\n• приёмка и выдача товара\n• учёт остатков\n\n'
                       'Требования:\n• внимательность\n\n'
                       'Условия:\n• смены день/ночь\n• служебный транспорт от метро',
    },
    {
        'title': 'Медицинская сестра', 'category': 'Медицина и фармацевтика',
        'company_name': 'Городская поликлиника № 7', 'city': 'Казань',
        'salary_from': 48000, 'salary_to': 60000,
        'employment': 'full', 'schedule': 'full_day', 'experience': '1-3',
        'description': 'Обязанности:\n• помощь врачу на приёме\n• выполнение процедур\n\n'
                       'Требования:\n• среднее медицинское образование\n• действующий сертификат\n\n'
                       'Условия:\n• пятидневка\n• полный соцпакет',
    },
    {
        'title': 'Бухгалтер', 'category': 'Бухгалтерия и финансы',
        'company_name': 'ООО «СтройМатериалы»', 'city': 'Москва',
        'salary_from': 90000, 'salary_to': 120000,
        'employment': 'full', 'schedule': 'flexible', 'experience': '3-6',
        'description': 'Обязанности:\n• первичная документация\n• расчёт зарплаты\n• сдача отчётности\n\n'
                       'Требования:\n• уверенное знание 1С\n• опыт от 3 лет\n\n'
                       'Условия:\n• гибкое начало дня\n• офис рядом с метро',
    },
    {
        'title': 'Тестировщик', 'category': 'Информационные технологии',
        'company_name': 'Студия разработки «Код»', 'city': 'Москва',
        'salary_from': 70000, 'salary_to': None,
        'employment': 'full', 'schedule': 'remote', 'experience': 'none',
        'description': 'Обязанности:\n• ручное тестирование сайтов и приложений\n• описание найденных ошибок\n\n'
                       'Требования:\n• внимательность\n• базовое понимание, как работают сайты\n\n'
                       'Условия:\n• полностью удалённо из любого города\n• наставник на испытательный срок',
    },
    {
        'title': 'Повар горячего цеха', 'category': 'Общепит и гостиницы',
        'company_name': 'Ресторан «Волга»', 'city': 'Самара',
        'salary_from': None, 'salary_to': None,
        'employment': 'full', 'schedule': 'shifts', 'experience': '1-3',
        'description': 'Обязанности:\n• приготовление блюд горячего цеха\n• контроль качества продуктов\n\n'
                       'Требования:\n• опыт работы поваром от года\n• медицинская книжка\n\n'
                       'Условия:\n• зарплата по итогам собеседования\n• питание в смену',
    },
    {
        'title': 'Учитель начальных классов', 'category': 'Образование и наука',
        'company_name': 'Школа № 12', 'city': 'Казань',
        'salary_from': 52000, 'salary_to': 65000,
        'employment': 'full', 'schedule': 'full_day', 'experience': '1-3',
        'description': 'Обязанности:\n• ведение уроков в 1–4 классах\n• классное руководство\n\n'
                       'Требования:\n• педагогическое образование\n\n'
                       'Условия:\n• длинный оплачиваемый отпуск\n• методическая поддержка',
    },
]


class Command(BaseCommand):
    help = 'Создаёт примеры вакансий от вымышленного работодателя, чтобы посмотреть, как работает сайт.'

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true', help='Удалить примеры вакансий и не создавать новые.')

    @transaction.atomic
    def handle(self, *args, **options):
        removed, _ = Vacancy.objects.filter(owner__username=DEMO_USERNAME).delete()
        if options['clear']:
            User.objects.filter(username=DEMO_USERNAME).delete()
            self.stdout.write(self.style.SUCCESS(f'Примеры удалены ({removed}).'))
            return

        if not Category.objects.exists():
            call_command('loaddata', 'categories', verbosity=0)
        categories = {category.title: category for category in Category.objects.all()}
        owner, created = User.objects.get_or_create(
            username=DEMO_USERNAME,
            defaults={'first_name': 'Пример', 'last_name': 'работодателя', 'email': 'demo@example.com'},
        )
        if created:
            owner.set_unusable_password()
            owner.save(update_fields=['password'])
        Profile.objects.update_or_create(user=owner, defaults={
            'account_type': Profile.AccountType.ORGANIZATION,
            'organization_name': 'Примеры работодателей',
            'inn': DEMO_INN,
        })

        for data in DEMO_VACANCIES:
            data = dict(data, category=categories[data['category']])
            Vacancy.objects.create(
                owner=owner, status=Vacancy.Status.PUBLISHED, contact_email='demo@example.com', **data,
            )
        self.stdout.write(self.style.SUCCESS(
            f'Создано примеров вакансий: {len(DEMO_VACANCIES)}. Удалить их: python manage.py demo_vacancies --clear'
        ))
