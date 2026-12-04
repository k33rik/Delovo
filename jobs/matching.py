"""Подбор вакансий по ответам опросника.

Опыт и город — жёсткие условия: вакансию, где нужен больший опыт или
другой город, не показываем. Сфера, зарплата, занятость и график дают
баллы, по ним вакансии сортируются и считается процент совпадения.
"""
from dataclasses import dataclass, field
from functools import reduce
from operator import add

from django.db.models import Case, F, IntegerField, Q, Value, When

from .models import Category, Vacancy, normalize

# Ответ на вопрос «что вам нравится делать» → подходящие сферы.
INTERESTS = {
    'people': ('Общаться с людьми, консультировать и обслуживать', [
        'Продажи и обслуживание клиентов', 'Розничная торговля', 'Общепит и гостиницы', 'Красота и спорт',
    ]),
    'hands': ('Работать руками, с техникой и инструментами', [
        'Производство', 'Строительство и ремонт', 'Жилищно-коммунальное хозяйство',
    ]),
    'transport': ('Водить машину, перевозить и разгружать', [
        'Транспорт и водители', 'Склад и логистика',
    ]),
    'documents': ('Работать с документами, цифрами и законами', [
        'Бухгалтерия и финансы', 'Офис и делопроизводство', 'Юриспруденция', 'Управление персоналом',
    ]),
    'computer': ('Работать за компьютером, с программами и интернетом', [
        'Информационные технологии', 'Маркетинг и реклама',
    ]),
    'care': ('Лечить, учить и заботиться о других', [
        'Медицина и фармацевтика', 'Образование и наука', 'Домашний персонал',
    ]),
    'creative': ('Придумывать, рисовать, писать, выступать', [
        'Культура, искусство и медиа', 'Маркетинг и реклама',
    ]),
    'order': ('Следить за порядком и безопасностью', [
        'Охрана и безопасность', 'Госслужба и некоммерческие организации',
    ]),
    'nature': ('Работать на природе, с растениями и животными', [
        'Сельское хозяйство',
    ]),
}

EXPERIENCE_ORDER = [
    Vacancy.Experience.NONE,
    Vacancy.Experience.ONE_TO_THREE,
    Vacancy.Experience.THREE_TO_SIX,
    Vacancy.Experience.MORE_THAN_SIX,
]


@dataclass
class MatchItem:
    vacancy: Vacancy
    percent: int | None
    reasons: list[str]


@dataclass
class MatchResult:
    items: list[MatchItem]
    total: int
    categories: list[Category] = field(default_factory=list)


def categories_for(data):
    titles = {title for key in data.get('interests') or [] for title in INTERESTS[key][1]}
    chosen = {category.pk for category in data.get('categories') or []}
    return list(Category.objects.filter(Q(title__in=titles) | Q(pk__in=chosen)))


def match_vacancies(data, limit=20):
    queryset = Vacancy.objects.published().select_related('category')

    experience = data.get('experience') or Vacancy.Experience.NONE
    queryset = queryset.filter(experience__in=EXPERIENCE_ORDER[:EXPERIENCE_ORDER.index(experience) + 1])

    remote_ok = data.get('remote_ok')
    city = normalize(data.get('city'))
    if city:
        place = Q(city_key__contains=city)
        if remote_ok:
            place |= Q(schedule=Vacancy.Schedule.REMOTE)
        queryset = queryset.filter(place)

    categories = categories_for(data)
    criteria = []
    if categories:
        criteria.append((4, Q(category__in=categories), 'сфера'))
    salary = data.get('salary')
    if salary:
        criteria.append((
            2, Q(salary_to__gte=salary) | Q(salary_to__isnull=True, salary_from__gte=salary), 'зарплата',
        ))
    if data.get('employment'):
        criteria.append((1, Q(employment__in=data['employment']), 'занятость'))
    schedules = list(data.get('schedule') or [])
    if schedules:
        if remote_ok and Vacancy.Schedule.REMOTE not in schedules:
            schedules.append(Vacancy.Schedule.REMOTE)
        criteria.append((1, Q(schedule__in=schedules), 'график'))

    if criteria:
        annotations = {
            f'match_{index}': Case(When(condition, then=Value(weight)), default=Value(0), output_field=IntegerField())
            for index, (weight, condition, _) in enumerate(criteria)
        }
        queryset = (
            queryset.annotate(**annotations)
            .annotate(score=reduce(add, (F(name) for name in annotations)))
            .filter(score__gt=0)
            .order_by('-score', '-created_at')
        )
    max_score = sum(weight for weight, _, _ in criteria)

    items = []
    for vacancy in queryset[:limit]:
        reasons = [label for index, (_, _, label) in enumerate(criteria) if getattr(vacancy, f'match_{index}')]
        percent = round(100 * vacancy.score / max_score) if max_score else None
        items.append(MatchItem(vacancy, percent, reasons))
    return MatchResult(items=items, total=queryset.count(), categories=categories)
