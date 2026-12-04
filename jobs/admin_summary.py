"""Сводка для главной страницы админки: вакансии на проверке и активность за неделю."""
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .models import Application, Feedback, Vacancy

DAYS = 7


@dataclass
class WeekRow:
    title: str
    count: int
    previous: int
    url: str
    note: str = ''

    @property
    def delta(self):
        return self.count - self.previous


def changelist(model, **params):
    url = reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_changelist')
    return f'{url}?{urlencode(params)}' if params else url


def build_admin_summary(now=None):
    now = now or timezone.now()
    week_ago = now - timedelta(days=DAYS)
    two_weeks_ago = week_ago - timedelta(days=DAYS)
    since = timezone.localtime(week_ago).isoformat(sep=' ', timespec='seconds')

    def week_counts(queryset, field):
        return (
            queryset.filter(**{f'{field}__gte': week_ago}).count(),
            queryset.filter(**{f'{field}__gte': two_weeks_ago, f'{field}__lt': week_ago}).count(),
        )

    User = get_user_model()
    users, users_before = week_counts(User.objects.all(), 'date_joined')
    organizations = User.objects.filter(
        date_joined__gte=week_ago, profile__account_type=Profile.AccountType.ORGANIZATION,
    ).count()
    vacancies, vacancies_before = week_counts(Vacancy.objects.all(), 'created_at')
    applications, applications_before = week_counts(Application.objects.all(), 'created_at')

    on_moderation = Vacancy.objects.filter(status=Vacancy.Status.MODERATION)
    oldest = on_moderation.order_by('created_at').values_list('created_at', flat=True).first()

    return {
        'moderation_count': on_moderation.count(),
        'moderation_waiting_days': (now - oldest).days if oldest else None,
        'moderation_url': changelist(Vacancy, status__exact=Vacancy.Status.MODERATION),
        'feedback_count': Feedback.objects.filter(is_resolved=False).count(),
        'feedback_url': changelist(Feedback, is_resolved__exact=0),
        'week': [
            WeekRow(
                'Регистрации', users, users_before, changelist(User, date_joined__gte=since),
                f'из них организаций: {organizations}' if users else '',
            ),
            WeekRow('Новые вакансии', vacancies, vacancies_before, changelist(Vacancy, created_at__gte=since)),
            WeekRow('Отклики', applications, applications_before, changelist(Application, created_at__gte=since)),
        ],
        'days': DAYS,
    }
