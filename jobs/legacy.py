"""Переадресация со старых адресов с номерами (/vacancies/12/) на адреса со слагом.

Нужна для ссылок из уже отправленных писем и разосланных адресов. Сам сайт такие адреса больше не создаёт.
"""
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect

from accounts.models import Profile

from .models import Application, Vacancy


def _join(base, rest):
    return f'{base}{rest}' if rest else base


def vacancy(request, pk, rest=''):
    return redirect(_join(get_object_or_404(Vacancy, pk=pk).get_absolute_url(), rest), permanent=True)


def organization(request, pk, rest=''):
    profile = get_object_or_404(Profile, user_id=pk, account_type=Profile.AccountType.ORGANIZATION)
    return redirect(_join(profile.get_absolute_url(), rest), permanent=True)


def application_chat(request, pk):
    # Новый адрес содержит слаг из имени соискателя — показываем его только участникам переписки.
    if not request.user.is_authenticated:
        raise Http404
    application = get_object_or_404(
        Application.objects.select_related('vacancy', 'applicant'),
        Q(applicant=request.user) | Q(vacancy__owner=request.user), pk=pk,
    )
    return redirect(application.get_chat_url(), permanent=True)
