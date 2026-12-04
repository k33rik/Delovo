"""Уведомления пользователям: запись на сайте и, если нужно, письмо на почту.

Письмо отправляется без падения при ошибке почтового сервера: уведомление
на сайте важнее, а сбой почты не должен мешать откликнуться или сменить статус.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from .models import Application, Notification, Vacancy
from .templatetags.jobs_extras import ru_plural

logger = logging.getLogger(__name__)


def notify(user, text, url='', email=True, request=None):
    Notification.objects.create(user=user, text=text, url=url)
    if email:
        send_email(user, text, url, request)


def send_email(user, text, url='', request=None):
    if not user.email:
        return
    link = request.build_absolute_uri(url) if request and url else url
    body = f'Здравствуйте{", " + user.first_name if user.first_name else ""}!\n\n{text}\n'
    if link:
        body += f'\nПодробнее: {link}\n'
    body += f'\nКоманда «{settings.SITE_NAME}»'
    try:
        send_mail(f'{settings.SITE_NAME}: {text}', body, None, [user.email])
    except Exception:  # noqa: BLE001 — сбой почты не должен ломать основное действие
        logger.exception('Не удалось отправить письмо-уведомление пользователю %s', user.pk)


def welcome(user, is_organization, organization_name=''):
    """После регистрации: приветствие и подсказки, с чего начать. Только на сайте, без писем.

    Подсказки создаются раньше приветствия, чтобы в списке (свежие сверху) оно было первым.
    """
    if is_organization:
        tips = [
            ('Следите за откликами: в разделе «Статистика» видно просмотры вакансий, '
             'отклики по дням и сколько соискателей вы пригласили.', reverse('jobs:stats')),
            ('Разместите первую вакансию. Перед публикацией её проверит модератор — '
             'обычно это занимает не больше суток. Об итогах проверки придёт уведомление.',
             reverse('jobs:vacancy_create')),
        ]
        greeting = (f'Организация «{organization_name[:100]}» зарегистрирована на сайте «{settings.SITE_NAME}». '
                    'Добро пожаловать! Отклики соискателей и сообщения будут приходить сюда.')
    else:
        tips = [
            ('Не знаете, с чего начать? Пройдите подбор работы: несколько вопросов — '
             'и мы покажем подходящие вакансии.', reverse('jobs:job_match')),
            ('Заполните резюме: его можно прикладывать к откликам одной галочкой, '
             'а работодатели увидят ваш опыт и навыки.', reverse('jobs:resume')),
        ]
        greeting = (f'Вы зарегистрировались на сайте «{settings.SITE_NAME}». Добро пожаловать! '
                    'Ответы работодателей на ваши отклики и новые сообщения будут приходить сюда.')
    for text, url in tips:
        Notification.objects.create(user=user, text=text, url=url)
    Notification.objects.create(user=user, text=greeting, url=reverse('accounts:profile'))


def welcome_email(user, is_organization, organization_name='', request=None):
    """Письмо после регистрации. Сбой почты не мешает регистрации — ошибка уходит в журнал."""
    if not user.email:
        return

    def link(name):
        url = reverse(name)
        return request.build_absolute_uri(url) if request else url

    name = organization_name if is_organization else (user.first_name or user.username)
    if is_organization:
        start = (
            f'— разместите первую вакансию: {link("jobs:vacancy_create")}\n'
            '  перед публикацией её проверит модератор, обычно не больше суток;\n'
            f'— следите за просмотрами и откликами в статистике: {link("jobs:stats")}\n'
            '— отвечайте соискателям в переписке прямо на сайте.'
        )
    else:
        start = (
            f'— заполните резюме, чтобы прикладывать его к откликам: {link("jobs:resume")}\n'
            f'— пройдите подбор работы: несколько вопросов — и подходящие вакансии: {link("jobs:job_match")}\n'
            '— отмечайте понравившиеся вакансии сердечком и сравнивайте их в «Избранном».'
        )
    body = (
        f'Здравствуйте, {name}!\n\n'
        f'Вы зарегистрировались на сайте «{settings.SITE_NAME}» — {settings.SITE_TAGLINE.lower()}.\n\n'
        f'Имя пользователя для входа: {user.username}\n'
        f'Войти: {link("accounts:login")}\n\n'
        f'С чего начать:\n{start}\n\n'
        'Уведомления об откликах и сообщениях будут приходить на эту почту и в раздел «Уведомления» на сайте.\n\n'
        f'Забыли пароль? Восстановить его можно здесь: {link("accounts:password_reset")}\n'
        'Если вы не регистрировались на нашем сайте, просто не обращайте внимания на это письмо.\n\n'
        f'Команда «{settings.SITE_NAME}»'
    )
    try:
        send_mail(f'Добро пожаловать на «{settings.SITE_NAME}»!', body, None, [user.email])
    except Exception:  # noqa: BLE001 — сбой почты не должен ломать регистрацию
        logger.exception('Не удалось отправить приветственное письмо пользователю %s', user.pk)


def new_application(application, request=None):
    """Организации: пришёл новый отклик."""
    vacancy = application.vacancy
    if vacancy.owner is None:
        return
    name = application.applicant.get_full_name() or application.applicant.username
    notify(
        vacancy.owner, f'Новый отклик на вакансию «{vacancy.title}» от {name}',
        reverse('jobs:vacancy_applications', args=[vacancy.slug]), request=request,
    )


STATUS_TEXT = {
    Application.Status.VIEWED: 'Работодатель просмотрел ваш отклик на вакансию «{title}»',
    Application.Status.INVITED: 'Вас пригласили на собеседование по вакансии «{title}»',
    Application.Status.REJECTED: 'Работодатель отказал по вакансии «{title}»',
    Application.Status.NEW: 'Отклик на вакансию «{title}» снова отмечен как новый',
}


def application_status_changed(application, request=None):
    """Соискателю: работодатель сменил статус отклика. О просмотре — только на сайте."""
    text = STATUS_TEXT[application.status].format(title=application.vacancy.title)
    notify(
        application.applicant, text, reverse('jobs:my_applications'),
        email=application.status != Application.Status.VIEWED, request=request,
    )


def new_message(message, request=None):
    """Собеседнику: новое сообщение в переписке по отклику."""
    application = message.application
    vacancy = application.vacancy
    recipient = vacancy.owner if message.author_id == application.applicant_id else application.applicant
    if recipient is None:
        return
    author = message.author
    if author == vacancy.owner:
        name = getattr(getattr(author, 'profile', None), 'organization_name', '') or vacancy.company_name
    else:
        name = author.get_full_name() or author.username
    url = application.get_chat_url()
    unread = application.messages.filter(is_read=False, author=author).count()
    text = message_text(max(unread, 1), vacancy.title, name)

    # Одно уведомление на переписку: новые сообщения обновляют его и поднимают наверх, а не добавляют строки.
    existing = Notification.objects.filter(user=recipient, url=url).order_by('-created_at', '-id')
    current = existing.first()
    if current is None:
        notify(recipient, text, url, request=request)
        return
    existing.exclude(pk=current.pk).delete()
    Notification.objects.filter(pk=current.pk).update(text=text, is_read=False, created_at=timezone.now())
    # Письмо — только на первое сообщение после того, как человек увидел уведомление, иначе почту засыплет.
    if current.is_read:
        send_email(recipient, text, url, request)


def message_text(count, title, name):
    if count == 1:
        return f'Новое сообщение по вакансии «{title}» от {name}'
    new = ru_plural(count, 'новое,новых,новых')
    messages = ru_plural(count, 'сообщение,сообщения,сообщений')
    return f'{count} {new} {messages} по вакансии «{title}» от {name}'


def chat_seen(user, application):
    """Переписку открыли — её уведомление больше не новое (следующее сообщение снова придёт и письмом)."""
    Notification.objects.filter(user=user, url=application.get_chat_url(), is_read=False).update(is_read=True)


def new_review(review, request=None):
    """Организации: о ней оставили отзыв."""
    author = review.author.get_full_name() or review.author.username
    notify(
        review.organization, f'Новый отзыв о вашей организации от {author}: оценка {review.rating} из 5',
        reverse('jobs:employer_reviews', args=[review.organization.profile.slug]), request=request,
    )


def review_replied(review, request=None):
    """Автору: организация ответила на отзыв."""
    from .reviews import organization_name

    notify(
        review.author, f'{organization_name(review.organization)} ответила на ваш отзыв',
        reverse('jobs:employer_reviews', args=[review.organization.profile.slug]), request=request,
    )


MODERATION_TEXT = {
    Vacancy.Status.PUBLISHED: 'Вакансия «{title}» прошла проверку и опубликована',
    Vacancy.Status.REJECTED: 'Вакансия «{title}» отклонена модератором',
}


def vacancy_moderated(vacancy, request=None):
    """Организации: итог модерации вакансии."""
    if vacancy.owner is None or vacancy.status not in MODERATION_TEXT:
        return
    notify(
        vacancy.owner, MODERATION_TEXT[vacancy.status].format(title=vacancy.title),
        reverse('jobs:my_vacancies'), request=request,
    )
