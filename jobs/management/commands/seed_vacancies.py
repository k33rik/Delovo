import random
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Profile
from jobs.models import Category, Vacancy
from jobs.seed_data import CATEGORIES, CITIES, COMMON_CONDITIONS
from jobs.slugs import make_slug

PREFIX = 'seed-'  # логины вымышленных организаций: по нему --clear находит и удаляет всё созданное
REGIONS = ['77', '78', '16', '63', '73', '52', '66', '54', '02', '23', '36', '59', '61', '74']


def fake_inn(rng):
    """Вымышленный ИНН организации (10 цифр) с верной контрольной цифрой."""
    digits = [int(char) for char in rng.choice(REGIONS)] + [rng.randint(0, 9) for _ in range(7)]
    weights = [2, 4, 10, 3, 5, 9, 4, 6, 8]
    digits.append(sum(w * d for w, d in zip(weights, digits)) % 11 % 10)
    return ''.join(map(str, digits))


def bullets(rng, items, low, high):
    chosen = rng.sample(items, min(len(items), rng.randint(low, high)))
    return '\n'.join(f'• {item}' for item in chosen)


def salary(rng, low, high):
    """Вилка с разбросом ±10–15 %; иногда только «от» или «по договорённости»."""
    factor = rng.uniform(0.9, 1.15)
    salary_from, salary_to = round(low * factor, -3), round(high * factor, -3)
    roll = rng.random()
    if roll < 0.07:
        return None, None
    if roll < 0.2:
        return salary_from, None
    return salary_from, salary_to


class Command(BaseCommand):
    help = ('Наполняет сайт правдоподобными вакансиями от вымышленных организаций по всем сферам. '
            'Повторный запуск добавляет ещё; --clear удаляет всё созданное этой командой.')

    def add_arguments(self, parser):
        parser.add_argument('--count', type=int, default=100, help='Сколько вакансий добавить (по умолчанию 100).')
        parser.add_argument('--seed', type=int, default=None, help='Число для генератора — чтобы получить тот же набор.')
        parser.add_argument('--clear', action='store_true',
                            help='Удалить вымышленные организации и их вакансии (вместе с откликами и избранным на них).')

    @transaction.atomic
    def handle(self, *args, **options):
        if options['clear']:
            vacancies = Vacancy.objects.filter(owner__username__startswith=PREFIX).count()
            organizations, _ = User.objects.filter(username__startswith=PREFIX).delete()
            self.stdout.write(self.style.SUCCESS(f'Удалено вакансий: {vacancies} (и связанных записей: {organizations}).'))
            return
        if options['count'] < 1:
            raise CommandError('Укажите --count больше нуля.')

        if not Category.objects.exists():
            call_command('loaddata', 'categories', verbosity=0)
        categories = {category.slug: category for category in Category.objects.filter(slug__in=CATEGORIES)}
        missing = set(CATEGORIES) - set(categories)
        if missing:
            raise CommandError(f'Нет сфер: {", ".join(sorted(missing))}. Выполните loaddata categories.')

        rng = random.Random(options['seed'])
        employers = {slug: [self.employer(name, rng) for name in data['employers']] for slug, data in CATEGORIES.items()}
        now = timezone.now()
        slugs = list(CATEGORIES)
        created = []
        for number in range(options['count']):
            # По кругу через все сферы, чтобы каждая была заполнена, а порядок внутри круга — случайный.
            if number % len(slugs) == 0:
                rng.shuffle(slugs)
            slug = slugs[number % len(slugs)]
            created.append(self.vacancy(rng, categories[slug], CATEGORIES[slug], employers[slug], now))

        self.stdout.write(self.style.SUCCESS(
            f'Создано вакансий: {len(created)} в {len({v.category_id for v in created})} сферах '
            f'от {len({v.owner_id for v in created})} организаций. '
            f'Удалить все: python manage.py seed_vacancies --clear'
        ))

    def employer(self, name, rng):
        """Вымышленная организация: без пароля (войти нельзя), почта на зарезервированном домене example.com."""
        slug = make_slug(name, 'org', 60)
        user, created = User.objects.get_or_create(
            username=f'{PREFIX}{slug}', defaults={'email': f'{slug}@example.com'},
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
            Profile.objects.create(
                user=user, account_type=Profile.AccountType.ORGANIZATION, organization_name=name, inn=fake_inn(rng),
            )
        user.home_city = random.Random(name).choice(CITIES)  # у организации свой город, у части вакансий — другой
        user.display_name = name
        return user

    def vacancy(self, rng, category, data, employers, now):
        title, low, high, experience = rng.choice(data['jobs'])
        owner = rng.choice(employers)
        salary_from, salary_to = salary(rng, low, high)
        description = (
            f'Обязанности:\n{bullets(rng, data["duties"], 2, 4)}\n\n'
            f'Требования:\n{bullets(rng, data["requirements"], 2, 3)}\n\n'
            f'Условия:\n{bullets(rng, data["conditions"], 1, 2)}\n{bullets(rng, COMMON_CONDITIONS, 1, 3)}'
        )
        vacancy = Vacancy.objects.create(
            owner=owner, category=category, title=title, company_name=owner.display_name,
            city=owner.home_city if rng.random() < 0.7 else rng.choice(CITIES),
            employment=rng.choice(data.get('employments', ['full', 'full', 'full', 'part'])),
            schedule=rng.choice(data['schedules']),
            experience=experience, salary_from=salary_from, salary_to=salary_to,
            description=description, contact_email=owner.email, status=Vacancy.Status.PUBLISHED,
        )
        # Разные даты публикации за последний месяц и немного просмотров — как на живом сайте.
        Vacancy.objects.filter(pk=vacancy.pk).update(
            created_at=now - timedelta(days=rng.randint(0, 30), minutes=rng.randint(0, 24 * 60)),
            views_count=rng.randint(0, 150),
        )
        return vacancy
