"""Живые обновления по вебсокету (Django Channels): новые сообщения в переписке и счётчик непрочитанных.

Каждая открытая вкладка вошедшего пользователя подключена к /ws/live/ (jobs/consumers.py) и входит
в группу user-<id>. Отсюда события отправляются в эту группу; без вебсокета сайт работает как раньше.
"""
import logging
from urllib.parse import urlsplit

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import Resolver404, resolve

from . import notifications
from .context_processors import unread_messages
from .models import Application

logger = logging.getLogger(__name__)


def user_group(user_id):
    return f'user-{user_id}'


def send(user, payload):
    """Событие во все вкладки пользователя. Сбой канала не должен ломать отправку сообщения."""
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(layer.group_send)(user_group(user.pk), {'type': 'live.event', 'payload': payload})
    except Exception:
        logger.exception('Не удалось отправить событие по вебсокету пользователю %s', user.pk)


def partner_name(application, viewer_is_owner):
    """Как собеседник подписан в переписке: для организации — соискатель, для соискателя — компания."""
    if viewer_is_owner:
        applicant = application.applicant
        return applicant.get_full_name() or applicant.username
    return application.vacancy.company_name


def message_html(message, viewer, is_owner):
    return render_to_string('jobs/_chat_message.html', {
        'message': message,
        'is_mine': message.author_id == viewer.pk,
        'partner_name': partner_name(message.application, is_owner),
    })


def send_unread(user):
    send(user, {'type': 'unread', 'unread': unread_messages(user)})


def new_message(message):
    """Обоим участникам: собеседнику — сообщение, счётчик и подсказка; автору — сообщение для других его вкладок."""
    application = message.application
    vacancy = application.vacancy
    for viewer in (application.applicant, vacancy.owner):
        if viewer is None:
            continue
        is_owner = viewer.pk == vacancy.owner_id
        mine = message.author_id == viewer.pk
        send(viewer, {
            'type': 'message',
            'chat': application.get_chat_url(),
            'id': f'm{message.pk}',
            'html': message_html(message, viewer, is_owner),
            'mine': mine,
            'from': partner_name(application, is_owner),
            'vacancy': vacancy.title,
            'unread': unread_messages(viewer),
        })


def mark_read(user, chat_url):
    """Вкладка с открытой перепиской получила сообщение — отмечаем его прочитанным и сообщаем автору."""
    try:
        match = resolve(urlsplit(chat_url or '').path)
    except Resolver404:
        return
    if match.view_name != 'jobs:application_chat':
        return
    application = (
        Application.objects.select_related('vacancy', 'applicant')
        .filter(Q(applicant=user) | Q(vacancy__owner=user))
        .filter(vacancy__slug=match.kwargs['slug'], slug=match.kwargs['applicant'])
        .first()
    )
    if application is None:
        return
    updated = application.messages.filter(is_read=False).exclude(author=user).update(is_read=True)
    notifications.chat_seen(user, application)
    if updated:
        send_unread(user)
        partner = application.vacancy.owner if user.pk == application.applicant_id else application.applicant
        if partner is not None:
            send(partner, {'type': 'read', 'chat': application.get_chat_url()})
