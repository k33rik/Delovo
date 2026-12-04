import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.views import (
    LoginView, LogoutView, PasswordResetCompleteView, PasswordResetConfirmView,
    PasswordResetDoneView, PasswordResetView,
)
from django.core.cache import cache
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import dateformat, timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import CreateView

from jobs.cities import canonical_city
from jobs.notifications import notify, welcome, welcome_email

from .forms import (
    AccountDeleteForm, CityForm, OrganizationEditForm, OwnPasswordResetForm, PasswordCheckForm, ProfileEditForm,
    RegisterForm,
)
from .models import PersonalDataConsent, Profile, is_organization


class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    """Выход только POST-запросом: так его нельзя вызвать чужой ссылкой."""


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = 'accounts/register.html'
    success_url = reverse_lazy('jobs:home')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('jobs:home')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        PersonalDataConsent.objects.create(
            user=self.object, ip_address=self.request.META.get('REMOTE_ADDR') or None,
        )
        profile = form.save_profile(self.object)
        welcome(self.object, profile.is_organization, profile.organization_name)
        welcome_email(self.object, profile.is_organization, profile.organization_name, self.request)
        login(self.request, self.object)
        return response


PASSWORD_CHECK_VALID = 10 * 60      # сколько действует подтверждение текущего пароля, секунд
PASSWORD_MAX_ATTEMPTS = 5           # неверных попыток до блокировки
PASSWORD_LOCK_SECONDS = 15 * 60     # блокировка проверки и пауза между письмами-предупреждениями


def _attempts_key(user):
    return f'password-check-attempts:{user.pk}'


def _warn_suspicious(request):
    """Письмо и уведомление о неверном пароле — не чаще раза в 15 минут."""
    user = request.user
    if not cache.add(f'password-check-warned:{user.pk}', True, PASSWORD_LOCK_SECONDS):
        return
    when = dateformat.format(timezone.localtime(), 'j E, H:i')
    ip = request.META.get('REMOTE_ADDR') or 'неизвестен'
    notify(
        user,
        f'Подозрительная активность: при смене пароля введён неверный текущий пароль ({when}, IP {ip}). '
        'Если это были не вы, смените пароль.',
        reverse('accounts:password_change'), request=request,
    )


@login_required
def password_check(request):
    """Шаг 1 из 2: проверка текущего пароля перед сменой."""
    key = _attempts_key(request.user)
    attempts = cache.get(key, 0)
    form = PasswordCheckForm(request.POST or None)
    if attempts >= PASSWORD_MAX_ATTEMPTS:
        form = PasswordCheckForm()
        messages.error(request, 'Слишком много неверных попыток. Проверка пароля заблокирована на 15 минут.')
        return render(request, 'accounts/password_change.html', {'form': form, 'locked': True})

    if request.method == 'POST' and form.is_valid():
        if request.user.check_password(form.cleaned_data['current_password']):
            cache.delete(key)
            request.session['password_verified_at'] = time.time()
            messages.success(request, 'Пароль верный. Теперь придумайте новый пароль.')
            return redirect('accounts:password_change_new')
        cache.set(key, attempts + 1, PASSWORD_LOCK_SECONDS)
        _warn_suspicious(request)
        form.add_error('current_password', 'Пароль неверный.')
        messages.warning(
            request, 'Пароль неверный. На вашу почту отправлено предупреждение о попытке смены пароля.',
        )
    return render(request, 'accounts/password_change.html', {'form': form})


@login_required
def password_change_new(request):
    """Шаг 2 из 2: новый пароль. Доступен 10 минут после проверки текущего."""
    verified_at = request.session.get('password_verified_at', 0)
    if time.time() - verified_at > PASSWORD_CHECK_VALID:
        request.session.pop('password_verified_at', None)
        messages.info(request, 'Сначала подтвердите текущий пароль.')
        return redirect('accounts:password_change')
    form = SetPasswordForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        update_session_auth_hash(request, form.user)
        request.session.pop('password_verified_at', None)
        notify(request.user, 'Пароль от вашей учётной записи изменён. Если это были не вы, восстановите доступ через «Забыли пароль?».',
               reverse('accounts:password_reset'), request=request)
        messages.success(request, 'Пароль изменён.')
        return redirect('accounts:profile')
    return render(request, 'accounts/password_new.html', {'form': form})


class CustomPasswordResetView(PasswordResetView):
    """Письмо со ссылкой для смены пароля. Ответ одинаковый, есть ли такая почта или нет."""

    template_name = 'accounts/password_reset.html'
    email_template_name = 'accounts/password_reset_email.txt'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')
    extra_email_context = {'site_name': settings.SITE_NAME}
    # Ошибку отправки Django сам пишет в журнал и всё равно показывает «Проверьте почту»:
    # иначе по сообщению об ошибке можно было бы узнать, зарегистрирована ли почта.

    def get_form(self, form_class=None):
        # Вошедший пользователь почту не вводит: ссылка уходит только на почту его учётной записи.
        if self.request.user.is_authenticated:
            return OwnPasswordResetForm(self.request.user, **self.get_form_kwargs())
        return super().get_form(form_class)


class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password_reset_complete')


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'


DELETE_CODE_VALID = 10 * 60   # код удаления действует 10 минут
DELETE_CODE_ATTEMPTS = 5
DELETE_CODE_RESEND = 60       # отправить код повторно можно через минуту


def _send_delete_code(request):
    """Создаёт одноразовый код и отправляет его на почту. В сессии хранится только хеш."""
    sent_at = request.session.get('delete_code_sent_at', 0)
    wait = int(DELETE_CODE_RESEND - (time.time() - sent_at))
    if wait > 0:
        messages.info(request, f'Код уже отправлен. Запросить новый можно через {wait} с.')
        return
    code = f'{secrets.randbelow(1_000_000):06d}'
    try:
        send_mail(
            f'{settings.SITE_NAME}: код для удаления учётной записи',
            f'Здравствуйте!\n\nКто-то, возможно вы, хочет удалить учётную запись «{request.user.username}» '
            f'на сайте «{settings.SITE_NAME}».\n\nКод подтверждения: {code}\n\n'
            'Код действует 10 минут. Если вы не собирались удалять учётную запись, '
            'никому не сообщайте код и смените пароль.\n\n'
            f'Команда «{settings.SITE_NAME}»',
            None, [request.user.email],
        )
    except Exception:  # noqa: BLE001 — человек уже вошёл, скрывать сбой почты не нужно
        messages.error(request, 'Не удалось отправить письмо: почтовый сервер не отвечает. Попробуйте позже.')
        return
    request.session.update({
        'delete_code_hash': make_password(code),
        'delete_code_expires': time.time() + DELETE_CODE_VALID,
        'delete_code_attempts': 0,
        'delete_code_sent_at': time.time(),
    })
    messages.success(request, f'Код отправлен на {request.user.email}. Он действует 10 минут.')


def _clear_delete_code(session):
    for key in ('delete_code_hash', 'delete_code_expires', 'delete_code_attempts', 'delete_code_sent_at'):
        session.pop(key, None)


def _check_delete_code(request, code):
    """Проверяет код; после 5 ошибок или по истечении срока код сгорает."""
    session = request.session
    if not session.get('delete_code_hash') or time.time() > session.get('delete_code_expires', 0):
        _clear_delete_code(session)
        return 'Код устарел или не запрошен. Отправьте новый код.'
    if check_password(code, session['delete_code_hash']):
        return None
    session['delete_code_attempts'] = session.get('delete_code_attempts', 0) + 1
    if session['delete_code_attempts'] >= DELETE_CODE_ATTEMPTS:
        _clear_delete_code(session)
        return 'Код неверный. Попытки закончились — отправьте новый код.'
    return f'Код неверный. Осталось попыток: {DELETE_CODE_ATTEMPTS - session["delete_code_attempts"]}.'


@login_required
def account_delete(request):
    """Удаление учётной записи с подтверждением одноразовым кодом из письма."""
    user = request.user
    if user.is_staff:
        messages.error(request, 'Учётную запись администратора можно удалить только через раздел «Управление сайтом».')
        return redirect('accounts:profile')
    by_email = bool(user.email)
    form = AccountDeleteForm(by_email=by_email)
    if request.method == 'POST' and request.POST.get('action') == 'send_code' and by_email:
        _send_delete_code(request)
        return redirect('accounts:account_delete')
    if request.method == 'POST' and request.POST.get('action') == 'delete':
        form = AccountDeleteForm(request.POST, by_email=by_email)
        if form.is_valid():
            if by_email:
                error = _check_delete_code(request, form.cleaned_data['code'].strip())
                if error:
                    form.add_error('code', error)
            elif not user.check_password(form.cleaned_data['password']):
                form.add_error('password', 'Пароль неверный.')
        if form.is_valid():
            email, name = user.email, user.username
            logout(request)
            user.delete()
            if email:
                try:
                    send_mail(
                        f'{settings.SITE_NAME}: учётная запись удалена',
                        f'Учётная запись «{name}» и все её данные удалены с сайта «{settings.SITE_NAME}». '
                        'Будем рады видеть вас снова.',
                        None, [email],
                    )
                except Exception:  # noqa: BLE001 — запись уже удалена, письмо не обязательно
                    pass
            return redirect('jobs:home')
    return render(request, 'accounts/account_delete.html', {
        'form': form,
        'by_email': by_email,
        'code_sent': bool(request.session.get('delete_code_hash')),
        'is_organization': is_organization(user),
    })


@login_required
@require_POST
def set_city(request):
    """Город из окна в шапке: вакансии этого города идут первыми в списке, на главной и в подборе."""
    form = CityForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Название города слишком длинное.')
        return redirect(_safe_next(request))
    city = '' if request.POST.get('reset') else form.cleaned_data['city']
    # Написание — как в справочнике или вакансиях («санкт-петербург» → «Санкт-Петербург»).
    city, vacancy_count = canonical_city(city) if city else ('', 0)
    profile, _ = Profile.objects.get_or_create(user=request.user)
    profile.city = city
    profile.save(update_fields=['city'])
    if not city:
        messages.success(request, 'Город сброшен: вакансии показываются в обычном порядке.')
    elif vacancy_count:
        messages.success(request, f'Ваш город — {city}. Вакансии этого города теперь показываются первыми.')
    else:
        messages.info(request, f'Ваш город — {city}. Вакансий в этом городе пока нет, показываем остальные.')
    return redirect(_safe_next(request))


def _safe_next(request):
    next_url = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return next_url
    return reverse('jobs:home')


@login_required
def profile(request):
    form = ProfileEditForm(request.POST or None, instance=request.user)
    organization_form = None
    if is_organization(request.user):
        organization_form = OrganizationEditForm(request.POST or None, instance=request.user.profile)
    forms_valid = form.is_valid() and (organization_form is None or organization_form.is_valid())
    if request.method == 'POST' and forms_valid:
        form.save()
        if organization_form:
            organization_form.save()
        messages.success(request, 'Данные профиля сохранены.')
        return redirect('accounts:profile')
    return render(request, 'accounts/profile.html', {
        'form': form,
        'organization_form': organization_form,
        'is_organization': organization_form is not None,
    })
