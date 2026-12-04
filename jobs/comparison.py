"""Сравнительный анализ избранных вакансий.

По выбранным вакансиям определяем, что у них общего (сфера, график,
занятость), и оцениваем каждую по 100-балльной шкале: зарплата — до 40,
совпадение с предпочтениями — до 40, низкие требования к опыту — до 20.
"""
from collections import Counter
from dataclasses import dataclass
from urllib.parse import urlencode

from django.urls import reverse

from .matching import EXPERIENCE_ORDER

MAX_COMPARED = 6


def money(number):
    return f'{number:,}'.replace(',', ' ') + ' ₽'


def salary_value(vacancy):
    """Одно число для сравнения: середина вилки или указанная граница."""
    if vacancy.salary_from and vacancy.salary_to:
        return (vacancy.salary_from + vacancy.salary_to) // 2
    return vacancy.salary_from or vacancy.salary_to or None


def experience_rank(vacancy):
    return EXPERIENCE_ORDER.index(vacancy.experience) if vacancy.experience in EXPERIENCE_ORDER else 0


@dataclass
class Cell:
    text: str
    best: bool = False
    common: bool = False


@dataclass
class Row:
    label: str
    cells: list[Cell]


@dataclass
class Preference:
    value: object
    label: str
    count: int


@dataclass
class Scored:
    vacancy: object
    score: int
    reasons: list[str]


@dataclass
class Comparison:
    vacancies: list
    rows: list[Row]
    scored: list[Scored]
    best: Scored
    insights: list[str]
    similar_url: str


def preference(vacancies, key, label):
    """Значение, которое встречается хотя бы в двух вакансиях чаще остальных."""
    counts = Counter(key(vacancy) for vacancy in vacancies)
    value, count = counts.most_common(1)[0]
    if count < 2 or not value:
        return None
    sample = next(vacancy for vacancy in vacancies if key(vacancy) == value)
    return Preference(value, label(sample), count)


def score_vacancies(vacancies, salaries, prefs):
    known = [value for value in salaries if value]
    low, high = (min(known), max(known)) if known else (0, 0)
    average = sum(known) / len(known) if known else 0
    scored = []
    for vacancy, salary in zip(vacancies, salaries):
        score, reasons = 0, []
        if salary:
            share = 1 if high == low else (salary - low) / (high - low)
            score += round(40 * share)
            if len(known) > 1 and salary == high:
                reasons.append('самая высокая зарплата')
            elif salary > average:
                reasons.append('зарплата выше средней среди выбранных')
        if prefs['category'] and vacancy.category.slug == prefs['category'].value:
            score += 20
            reasons.append(f'сфера «{prefs["category"].label}», которая нравится вам чаще всего')
        if prefs['schedule'] and vacancy.schedule == prefs['schedule'].value:
            score += 10
            reasons.append(f'подходящий график ({prefs["schedule"].label.lower()})')
        if prefs['employment'] and vacancy.employment == prefs['employment'].value:
            score += 10
            reasons.append(f'подходящая занятость ({prefs["employment"].label.lower()})')
        rank = experience_rank(vacancy)
        score += round(20 * (1 - rank / (len(EXPERIENCE_ORDER) - 1)))
        if rank == 0:
            reasons.append('не нужен опыт работы')
        scored.append(Scored(vacancy, score, reasons))
    return scored


def build_rows(vacancies, salaries, prefs, scored):
    known = [value for value in salaries if value]
    top_salary = max(known) if len(known) > 1 else None
    min_rank = min(experience_rank(vacancy) for vacancy in vacancies)
    ranks_differ = len({experience_rank(vacancy) for vacancy in vacancies}) > 1
    top_score = max(item.score for item in scored)

    def common_row(label, key, display, pref):
        return Row(label, [
            Cell(display(vacancy), common=bool(pref) and key(vacancy) == pref.value) for vacancy in vacancies
        ])

    return [
        Row('Зарплата', [
            Cell(vacancy.salary_display, best=top_salary is not None and salary == top_salary)
            for vacancy, salary in zip(vacancies, salaries)
        ]),
        common_row('Сфера', lambda v: v.category.slug, lambda v: v.category.title, prefs['category']),
        common_row('Город', lambda v: v.city_key, lambda v: v.city, prefs['city']),
        common_row('Занятость', lambda v: v.employment, lambda v: v.get_employment_display(), prefs['employment']),
        common_row('График', lambda v: v.schedule, lambda v: v.get_schedule_display(), prefs['schedule']),
        Row('Опыт работы', [
            Cell(vacancy.get_experience_display(), best=ranks_differ and experience_rank(vacancy) == min_rank)
            for vacancy in vacancies
        ]),
        Row('Компания', [Cell(vacancy.company_name) for vacancy in vacancies]),
        Row('Оценка соответствия', [
            Cell(f'{item.score} из 100', best=item.score == top_score) for item in scored
        ]),
    ]


def build_insights(vacancies, salaries, prefs):
    total = len(vacancies)
    known = [value for value in salaries if value]
    insights = []
    if known:
        text = f'Зарплата в выбранных вакансиях — от {money(min(known))} до {money(max(known))}'
        text += f', в среднем {money(int(round(sum(known) / len(known), -3)))}.' if len(known) > 1 else '.'
        missing = total - len(known)
        if missing:
            text += f' Ещё в {missing} из {total} зарплата не указана: уточните её у работодателя.'
        insights.append(text)
    else:
        insights.append('Ни в одной из выбранных вакансий не указана зарплата: уточните её у работодателей.')

    if prefs['category']:
        insights.append(
            f'Чаще всего вам нравится сфера «{prefs["category"].label}»: {prefs["category"].count} из {total}.'
        )
    else:
        insights.append('Вакансии из разных сфер. Если не можете выбрать, пройдите подбор работы.')
    if prefs['schedule']:
        insights.append(f'График: в {prefs["schedule"].count} из {total} — {prefs["schedule"].label.lower()}.')
    if prefs['employment']:
        insights.append(f'Занятость: в {prefs["employment"].count} из {total} — {prefs["employment"].label.lower()}.')

    ranks = [experience_rank(vacancy) for vacancy in vacancies]
    if max(ranks) == 0:
        insights.append('Ни в одной из вакансий не требуется опыт работы.')
    elif min(ranks) == 0:
        insights.append(f'Без опыта можно устроиться в {ranks.count(0)} из {total}.')

    cities = {vacancy.city_key: vacancy.city for vacancy in vacancies}
    if len(cities) == 1:
        insights.append(f'Все вакансии в одном городе: {next(iter(cities.values()))}.')
    else:
        insights.append(f'Вакансии в разных городах: {", ".join(sorted(cities.values()))}.')
    return insights


def similar_url(vacancies, salaries, prefs):
    """Ссылка на опросник подбора с ответами, выведенными из избранного."""
    params = [('experience', EXPERIENCE_ORDER[max(experience_rank(vacancy) for vacancy in vacancies)])]
    if prefs['category']:
        params.append(('categories', prefs['category'].value))
    if prefs['schedule']:
        params.append(('schedule', prefs['schedule'].value))
    if prefs['employment']:
        params.append(('employment', prefs['employment'].value))
    known = [value for value in salaries if value]
    if known:
        params.append(('salary', min(known) // 1000 * 1000))
    if prefs['city'] and prefs['city'].count == len(vacancies):
        params.append(('city', prefs['city'].label))
    return f'{reverse("jobs:job_match")}?{urlencode(params)}'


def compare_vacancies(vacancies):
    salaries = [salary_value(vacancy) for vacancy in vacancies]
    prefs = {
        'category': preference(vacancies, lambda v: v.category.slug, lambda v: v.category.title),
        'schedule': preference(vacancies, lambda v: v.schedule, lambda v: v.get_schedule_display()),
        'employment': preference(vacancies, lambda v: v.employment, lambda v: v.get_employment_display()),
        'city': preference(vacancies, lambda v: v.city_key, lambda v: v.city),
    }
    scored = score_vacancies(vacancies, salaries, prefs)
    return Comparison(
        vacancies=vacancies,
        rows=build_rows(vacancies, salaries, prefs, scored),
        scored=scored,
        best=max(scored, key=lambda item: item.score),
        insights=build_insights(vacancies, salaries, prefs),
        similar_url=similar_url(vacancies, salaries, prefs),
    )
