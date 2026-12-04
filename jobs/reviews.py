"""Отзывы о работодателях: кто может оставить отзыв и сводка оценок."""
from django.db.models import Avg, Count

from accounts.models import is_organization

from .models import Application, Review


def can_review(user, organization):
    """Отзыв может оставить только соискатель, которого организация пригласила на собеседование."""
    return (
        user.is_authenticated
        and user.pk != organization.pk
        and is_organization(organization)
        and Application.objects.filter(
            applicant=user, vacancy__owner=organization, status=Application.Status.INVITED,
        ).exists()
    )


def visible_reviews(organization):
    return Review.objects.filter(organization=organization, is_hidden=False).select_related('author')


def rating_summary(organization):
    """Средняя оценка (с одним знаком) и число видимых отзывов."""
    data = visible_reviews(organization).aggregate(average=Avg('rating'), count=Count('id'))
    average = round(data['average'], 1) if data['average'] is not None else None
    return {'average': average, 'count': data['count'], 'stars': round(average) if average else 0}


def organization_name(organization):
    profile = getattr(organization, 'profile', None)
    return (profile.organization_name if profile and profile.organization_name else '') or organization.username
