from pathlib import Path

from django.conf import settings
from django.db.models import Q
from django.utils.functional import SimpleLazyObject

from accounts.models import is_organization, user_city


def favorite_ids(user):
    if not user.is_authenticated:
        return set()
    return set(user.favorites.filter(vacancy__status='published').values_list('vacancy_id', flat=True))


def static_version():
    """Время последнего изменения стилей, скриптов и значка сайта: добавляется к ссылкам как ?v=,
    чтобы браузер не показывал устаревшие файлы из кэша."""
    latest = 0
    for folder in settings.STATICFILES_DIRS:
        for path in Path(folder).rglob('*'):
            if path.suffix in ('.css', '.js', '.svg'):
                latest = max(latest, int(path.stat().st_mtime))
    return latest


def unread_notifications(user):
    if not user.is_authenticated:
        return 0
    return user.notifications.filter(is_read=False).count()


def unread_messages(user):
    """Непрочитанные сообщения собеседников во всех переписках пользователя."""
    if not user.is_authenticated:
        return 0
    from .models import Message

    return (
        Message.objects.filter(is_read=False)
        .filter(Q(application__applicant=user) | Q(application__vacancy__owner=user))
        .exclude(author=user)
        .count()
    )


def site(request):
    return {
        'SITE_NAME': settings.SITE_NAME,
        'SITE_TAGLINE': settings.SITE_TAGLINE,
        'STATIC_VERSION': SimpleLazyObject(static_version),
        # Запрос в БД выполняется, только если шаблон обратился к переменной.
        'favorite_ids': SimpleLazyObject(lambda: favorite_ids(request.user)),
        # Гостю ссылки на размещение показываем: после входа организация сможет разместить вакансию.
        'can_post_vacancies': not request.user.is_authenticated or is_organization(request.user),
        'is_organization': is_organization(request.user),
        'unread_notifications': SimpleLazyObject(lambda: unread_notifications(request.user)),
        'unread_messages': SimpleLazyObject(lambda: unread_messages(request.user)),
        'user_city': user_city(request.user),
    }
