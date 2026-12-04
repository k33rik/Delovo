"""Статистика вакансий организации: просмотры, избранное, отклики и их статусы."""
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import Application, Vacancy

DAYS = 30


@dataclass
class DayBar:
    date: object
    count: int
    height: int  # процент от максимального дня, для столбика


def percent(part, whole):
    return round(100 * part / whole) if whole else 0


def build_stats(user):
    vacancies = list(
        Vacancy.objects.filter(owner=user)
        .annotate(
            favorite_count=Count('favorites', distinct=True),
            application_count=Count('applications', distinct=True),
            new_count=Count('applications', filter=Q(applications__status=Application.Status.NEW), distinct=True),
            invited_count=Count(
                'applications', filter=Q(applications__status=Application.Status.INVITED), distinct=True,
            ),
            rejected_count=Count(
                'applications', filter=Q(applications__status=Application.Status.REJECTED), distinct=True,
            ),
        )
        .order_by('-application_count', '-views_count', 'title')
    )
    for vacancy in vacancies:
        vacancy.conversion = percent(vacancy.application_count, vacancy.views_count)

    totals = {
        'vacancies': len(vacancies),
        'published': sum(v.status == Vacancy.Status.PUBLISHED for v in vacancies),
        'moderation': sum(v.status == Vacancy.Status.MODERATION for v in vacancies),
        'views': sum(v.views_count for v in vacancies),
        'favorites': sum(v.favorite_count for v in vacancies),
        'applications': sum(v.application_count for v in vacancies),
        'new': sum(v.new_count for v in vacancies),
        'invited': sum(v.invited_count for v in vacancies),
        'rejected': sum(v.rejected_count for v in vacancies),
    }
    totals['conversion'] = percent(totals['applications'], totals['views'])
    totals['invited_share'] = percent(totals['invited'], totals['applications'])

    today = timezone.localdate()
    start = today - timedelta(days=DAYS - 1)
    per_day = dict(
        Application.objects.filter(vacancy__owner=user, created_at__date__gte=start)
        .annotate(day=TruncDate('created_at'))
        .values_list('day')
        .annotate(count=Count('id'))
        .values_list('day', 'count')
    )
    peak = max(per_day.values(), default=0)
    days = []
    for offset in range(DAYS):
        day = start + timedelta(days=offset)
        count = per_day.get(day, 0)
        days.append(DayBar(day, count, percent(count, peak)))

    return {
        'vacancies': vacancies,
        'totals': totals,
        'days': days,
        'days_total': sum(per_day.values()),
        'peak': peak,
    }
