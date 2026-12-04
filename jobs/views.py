import random
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.paginator import Paginator
from django.db.models import Case, Count, F, IntegerField, Max, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, UpdateView

from django.contrib.auth.models import User
from django.utils import timezone

from accounts.models import Profile, is_organization, user_city

from . import live, notifications
from .comparison import MAX_COMPARED, compare_vacancies
from .forms import (
    ApplicationForm, FeedbackForm, JobMatchForm, MessageForm, ResumeForm, ReviewForm, ReviewReplyForm,
    VacancyForm, VacancySearchForm,
)
from .matching import match_vacancies
from .models import (
    Application, Category, Favorite, Message, Notification, Resume, Review, Vacancy, normalize, search_words,
)
from .reviews import can_review, organization_name, rating_summary, visible_reviews
from .stats import build_stats

VACANCIES_PER_PAGE = 10
RANDOM_ON_HOME = 3


def random_vacancies(queryset, count):
    """Случайные вакансии без ORDER BY RANDOM(): он медленный на большой таблице."""
    ids = list(queryset.values_list('pk', flat=True))
    chosen = random.sample(ids, min(count, len(ids)))
    by_id = queryset.select_related('category', 'owner__profile').in_bulk(chosen)
    return [by_id[pk] for pk in chosen]


def city_first(queryset, city):
    """Сначала вакансии города пользователя (выбран в шапке), затем остальные; внутри — прежний порядок."""
    key = normalize(city)
    if not key:
        return queryset
    return queryset.annotate(
        not_user_city=Case(When(city_key=key, then=Value(0)), default=Value(1), output_field=IntegerField()),
    ).order_by('not_user_city', *Vacancy._meta.ordering)


def home(request):
    categories = Category.objects.annotate(
        vacancy_count=Count('vacancies', filter=Q(vacancies__status=Vacancy.Status.PUBLISHED)),
    )
    published = Vacancy.objects.published()
    city = user_city(request.user)
    # «Может быть интересно» — сначала из своего города, недостающие — из остальных.
    featured = random_vacancies(published.filter(city_key=normalize(city)), RANDOM_ON_HOME) if city else []
    featured += random_vacancies(
        published.exclude(pk__in=[vacancy.pk for vacancy in featured]), RANDOM_ON_HOME - len(featured),
    )
    return render(request, 'jobs/home.html', {
        'categories': categories,
        'featured': featured,
        'latest': city_first(published.exclude(pk__in=[vacancy.pk for vacancy in featured]), city).select_related(
            'category', 'owner__profile',
        )[:6],
        'total': published.count(),
        'search_form': VacancySearchForm(),
    })


def filter_vacancies(queryset, data):
    # По началу слова: в индексе перед каждым словом пробел (build_search_index), поэтому
    # «водитель» находит «водителя», но не «руководителя».
    for word in search_words(data.get('q')):
        queryset = queryset.filter(search_index__contains=f' {word}')
    city = normalize(data.get('city'))
    if city:
        queryset = queryset.filter(city_key__contains=city)
    if data.get('category'):
        queryset = queryset.filter(category=data['category'])
    for field in ('employment', 'schedule', 'experience'):
        if data.get(field):
            queryset = queryset.filter(**{field: data[field]})
    salary = data.get('salary')
    if salary:
        queryset = queryset.filter(
            Q(salary_to__gte=salary) | Q(salary_to__isnull=True, salary_from__gte=salary),
        )
    return queryset


def vacancy_list(request):
    form = VacancySearchForm(request.GET or None)
    vacancies = Vacancy.objects.published().select_related('category', 'owner__profile')
    if form.is_valid():
        vacancies = filter_vacancies(vacancies, form.cleaned_data)
    # Если город указан в фильтре, порядок по своему городу ничего не меняет.
    city_priority = user_city(request.user) if not (form.is_valid() and form.cleaned_data.get('city')) else ''
    vacancies = city_first(vacancies, city_priority)
    page_obj = Paginator(vacancies, VACANCIES_PER_PAGE).get_page(request.GET.get('page'))
    return render(request, 'jobs/vacancy_list.html', {
        'form': form, 'page_obj': page_obj, 'city_priority': city_priority,
    })


@login_required
def job_match(request):
    # Без ответов (первый заход) город в опроснике — тот, что выбран в шапке.
    form = JobMatchForm(request.GET or None, initial={'city': user_city(request.user)})
    result = match_vacancies(form.cleaned_data) if form.is_valid() else None
    return render(request, 'jobs/job_match.html', {'form': form, 'result': result})


def count_view(request, vacancy, is_owner):
    """Один просмотр на сессию; владелец и модераторы не считаются."""
    if is_owner or request.user.is_staff or not vacancy.is_published:
        return
    seen = request.session.get('viewed_vacancies', [])
    if vacancy.pk in seen:
        return
    Vacancy.objects.filter(pk=vacancy.pk).update(views_count=F('views_count') + 1)
    request.session['viewed_vacancies'] = (seen + [vacancy.pk])[-500:]


def vacancy_detail(request, slug):
    vacancy = get_object_or_404(Vacancy.objects.select_related('category', 'owner__profile'), slug=slug)
    is_owner = request.user.is_authenticated and vacancy.owner_id == request.user.pk
    if not vacancy.is_published and not (is_owner or request.user.is_staff):
        raise Http404
    count_view(request, vacancy, is_owner)
    application = None
    if request.user.is_authenticated and not is_owner:
        application = Application.objects.filter(vacancy=vacancy, applicant=request.user).first()
    similar = (
        Vacancy.objects.published()
        .filter(category=vacancy.category)
        .exclude(pk=vacancy.pk)
        .select_related('category', 'owner__profile')[:3]
    )
    employer = vacancy.owner if vacancy.owner and is_organization(vacancy.owner) else None
    return render(request, 'jobs/vacancy_detail.html', {
        'vacancy': vacancy,
        'is_owner': is_owner,
        'application': application,
        'similar': similar,
        'employer': employer,
        'employer_summary': rating_summary(employer) if employer else None,
        'employer_reviews': visible_reviews(employer)[:2] if employer else [],
    })


@login_required
def vacancy_apply(request, slug):
    vacancy = get_object_or_404(Vacancy.objects.published(), slug=slug)
    if vacancy.owner_id == request.user.pk:
        messages.error(request, 'Нельзя откликнуться на собственную вакансию.')
        return redirect(vacancy)
    if Application.objects.filter(vacancy=vacancy, applicant=request.user).exists():
        messages.info(request, 'Вы уже откликались на эту вакансию.')
        return redirect(vacancy)

    resume = Resume.objects.filter(user=request.user).first()
    # Приостановленное резюме приложить нельзя: человек сейчас не ищет работу.
    form = ApplicationForm(request.POST or None, resume=resume if resume and resume.is_active else None)
    if request.method == 'POST' and form.is_valid():
        application = form.save(commit=False)
        application.vacancy = vacancy
        application.applicant = request.user
        application.save()
        notifications.new_application(application, request)
        messages.success(request, 'Отклик отправлен. Ответ работодателя появится в разделе «Мои отклики».')
        return redirect('jobs:my_applications')
    return render(request, 'jobs/apply.html', {'form': form, 'vacancy': vacancy, 'resume': resume})


@login_required
def resume_edit(request):
    if is_organization(request.user):
        messages.info(request, 'Резюме заполняют соискатели. У организации его нет.')
        return redirect('accounts:profile')
    resume = Resume.objects.filter(user=request.user).first()
    form = ResumeForm(request.POST or None, instance=resume, initial=None if resume else {'phone': '+7 '})
    if request.method == 'POST' and form.is_valid():
        resume = form.save(commit=False)
        resume.user = request.user
        resume.save()
        messages.success(request, 'Резюме сохранено. Его можно приложить к любому отклику.')
        return redirect('jobs:resume')
    return render(request, 'jobs/resume_form.html', {'form': form, 'resume': resume})


@login_required
@require_POST
def resume_toggle(request):
    """Приостановить резюме («временно не ищу работу») или возобновить его."""
    resume = get_object_or_404(Resume, user=request.user)
    resume.is_active = not resume.is_active
    resume.save(update_fields=['is_active', 'updated_at'])
    if resume.is_active:
        messages.success(request, 'Резюме снова активно: его можно прикладывать к откликам, работодатели его видят.')
    else:
        messages.info(request, 'Резюме приостановлено. Работодатели увидят, что вы сейчас не ищете работу.')
    return redirect('accounts:profile')


@login_required
def notification_list(request):
    items = list(request.user.notifications.all()[:100])
    unread = [item.pk for item in items if not item.is_read]
    if unread:
        Notification.objects.filter(pk__in=unread).update(is_read=True)
    return render(request, 'jobs/notifications.html', {'notifications': items, 'unread_ids': set(unread)})


def _organization_or_404(slug):
    return get_object_or_404(
        User.objects.select_related('profile'), profile__slug=slug,
        profile__account_type=Profile.AccountType.ORGANIZATION,
    )


def organization_detail(request, slug):
    """Страница организации: сколько у неё открытых вакансий и их список, оценка соискателей."""
    organization = _organization_or_404(slug)
    vacancies = Vacancy.objects.published().filter(owner=organization).select_related('category', 'owner__profile')
    page_obj = Paginator(vacancies, VACANCIES_PER_PAGE).get_page(request.GET.get('page'))
    return render(request, 'jobs/organization.html', {
        'organization': organization,
        'organization_name': organization_name(organization),
        'summary': rating_summary(organization),
        'page_obj': page_obj,
        'cities': vacancies.order_by('city').values_list('city', flat=True).distinct(),
        'is_owner': request.user.is_authenticated and request.user.pk == organization.pk,
    })


def employer_reviews(request, slug):
    """Отзывы об организации. Владелец организации может ответить на каждый отзыв."""
    organization = _organization_or_404(slug)
    is_owner = request.user.is_authenticated and request.user.pk == organization.pk
    if request.method == 'POST':
        if not is_owner:
            raise Http404
        review = get_object_or_404(Review, pk=request.POST.get('review'), organization=organization, is_hidden=False)
        reply_form = ReviewReplyForm(request.POST)
        if reply_form.is_valid():
            first_reply = not review.reply
            review.reply = reply_form.cleaned_data['reply']
            review.replied_at = timezone.now()
            review.save(update_fields=['reply', 'replied_at', 'updated_at'])
            if first_reply:
                notifications.review_replied(review, request)
            messages.success(request, 'Ответ опубликован. Автор отзыва получит уведомление.')
        else:
            messages.error(request, 'Напишите текст ответа.')
        return redirect(f'{reverse("jobs:employer_reviews", args=[slug])}#review-{review.pk}')

    my_review = None
    if request.user.is_authenticated:
        my_review = Review.objects.filter(organization=organization, author=request.user).first()
    return render(request, 'jobs/reviews.html', {
        'organization': organization,
        'organization_name': organization_name(organization),
        'summary': rating_summary(organization),
        'reviews': visible_reviews(organization),
        'my_review': my_review,
        'can_write': my_review is None and can_review(request.user, organization),
        'is_owner': is_owner,
        'vacancies': Vacancy.objects.published().filter(owner=organization)[:5],
    })


@login_required
def review_edit(request, slug):
    """Создать или изменить свой отзыв. Только для приглашённых на собеседование."""
    organization = _organization_or_404(slug)
    review = Review.objects.filter(organization=organization, author=request.user).first()
    if not can_review(request.user, organization):
        messages.info(request, 'Оставить отзыв можно, если работодатель пригласил вас на собеседование.')
        return redirect('jobs:employer_reviews', slug=slug)
    form = ReviewForm(request.POST or None, instance=review)
    if request.method == 'POST' and form.is_valid():
        created = review is None
        review = form.save(commit=False)
        review.organization = organization
        review.author = request.user
        review.save()
        if created:
            notifications.new_review(review, request)
        messages.success(request, 'Спасибо! Отзыв опубликован.' if created else 'Отзыв обновлён.')
        return redirect(f'{reverse("jobs:employer_reviews", args=[slug])}#review-{review.pk}')
    return render(request, 'jobs/review_form.html', {
        'form': form, 'review': review, 'organization': organization,
        'organization_name': organization_name(organization),
    })


@login_required
@require_POST
def review_delete(request, slug):
    get_object_or_404(Review, organization__profile__slug=slug, author=request.user).delete()
    messages.success(request, 'Ваш отзыв удалён.')
    return redirect('jobs:employer_reviews', slug=slug)


@login_required
@require_POST
def notification_delete(request):
    # Номер уведомления — в теле формы, а не в адресе: у уведомления нет названия для слага.
    pk = request.POST.get('notification', '')
    get_object_or_404(Notification, pk=pk if pk.isdigit() else None, user=request.user).delete()
    return redirect('jobs:notifications')


@login_required
@require_POST
def notifications_clear(request):
    removed, _ = request.user.notifications.all().delete()
    if removed:
        messages.success(request, f'Удалено уведомлений: {removed}.')
    return redirect('jobs:notifications')


@login_required
def organization_stats(request):
    if not is_organization(request.user):
        return render(request, 'jobs/organization_only.html', status=403)
    return render(request, 'jobs/stats.html', {'stats': build_stats(request.user)})


class OrganizationRequiredMixin(LoginRequiredMixin):
    """Размещать и редактировать вакансии могут только учётные записи организаций."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not is_organization(request.user):
            return render(request, 'jobs/organization_only.html', status=403)
        return super().dispatch(request, *args, **kwargs)


class VacancyCreateView(OrganizationRequiredMixin, CreateView):
    model = Vacancy
    form_class = VacancyForm
    template_name = 'jobs/vacancy_form.html'
    success_url = reverse_lazy('jobs:my_vacancies')

    def get_initial(self):
        return {
            'contact_email': self.request.user.email,
            'company_name': self.request.user.profile.organization_name,
        }

    def form_valid(self, form):
        form.instance.owner = self.request.user
        form.instance.status = Vacancy.Status.MODERATION
        messages.success(self.request, 'Вакансия отправлена на проверку. Обычно это занимает не больше суток.')
        return super().form_valid(form)


class VacancyUpdateView(OrganizationRequiredMixin, UpdateView):
    model = Vacancy
    form_class = VacancyForm
    template_name = 'jobs/vacancy_form.html'
    success_url = reverse_lazy('jobs:my_vacancies')

    def get_queryset(self):
        return Vacancy.objects.filter(owner=self.request.user)

    def form_valid(self, form):
        form.instance.status = Vacancy.Status.MODERATION
        form.instance.moderator_comment = ''
        messages.success(self.request, 'Изменения сохранены и отправлены на проверку.')
        return super().form_valid(form)


@login_required
@require_POST
def vacancy_archive(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, owner=request.user)
    vacancy.status = Vacancy.Status.ARCHIVED
    vacancy.save(update_fields=['status', 'updated_at'])
    messages.success(request, f'Вакансия «{vacancy.title}» снята с публикации.')
    return redirect('jobs:my_vacancies')


@login_required
def my_vacancies(request):
    vacancies = (
        Vacancy.objects.filter(owner=request.user)
        .select_related('category')
        .annotate(
            application_count=Count('applications'),
            new_count=Count('applications', filter=Q(applications__status=Application.Status.NEW)),
        )
    )
    return render(request, 'jobs/my_vacancies.html', {'vacancies': vacancies})


@login_required
def vacancy_applications(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, owner=request.user)
    applications = list(
        vacancy.applications.select_related('applicant', 'resume', 'resume__category').annotate(
            message_count=Count('messages'), unread_count=unread_messages_filter(request.user),
        )
    )
    new = [item for item in applications if item.status == Application.Status.NEW]
    if new:
        Application.objects.filter(pk__in=[item.pk for item in new]).update(status=Application.Status.VIEWED)
        for item in new:
            item.status = Application.Status.VIEWED
            notifications.application_status_changed(item, request)
    return render(request, 'jobs/vacancy_applications.html', {
        'vacancy': vacancy,
        'applications': applications,
        'status_choices': Application.Status.choices,
    })


@login_required
@require_POST
def application_status(request, slug, applicant):
    application = get_object_or_404(
        Application.objects.select_related('vacancy', 'applicant'),
        vacancy__slug=slug, slug=applicant, vacancy__owner=request.user,
    )
    status = request.POST.get('status')
    if status in Application.Status.values:
        changed = status != application.status
        application.status = status
        application.save(update_fields=['status'])
        if changed:
            notifications.application_status_changed(application, request)
        messages.success(request, 'Статус отклика обновлён. Соискатель получит уведомление.' if changed
                         else 'Статус отклика не изменился.')
    else:
        messages.error(request, 'Выберите статус из списка.')
    return redirect('jobs:vacancy_applications', slug=slug)


@login_required
def application_chat(request, slug, applicant):
    """Переписка по отклику: видят и пишут только соискатель и организация-владелец вакансии."""
    application = get_object_or_404(
        Application.objects.select_related('vacancy', 'vacancy__owner', 'applicant'),
        Q(applicant=request.user) | Q(vacancy__owner=request.user),
        vacancy__slug=slug, slug=applicant,
    )
    vacancy = application.vacancy
    is_owner = vacancy.owner_id == request.user.pk
    wants_json = 'application/json' in request.headers.get('Accept', '')
    form = MessageForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            message = form.save(commit=False)
            message.application = application
            message.author = request.user
            message.save()
            notifications.new_message(message, request)
            live.new_message(message)
            if wants_json:
                # Отправка со страницы скриптом: сообщение добавляется без перезагрузки.
                return JsonResponse({'id': f'm{message.pk}', 'html': live.message_html(message, request.user, is_owner)})
            return redirect(f'{application.get_chat_url()}#m{message.pk}')
        if wants_json:
            return JsonResponse({'errors': [str(error) for error in form.errors.get('text', [])]}, status=400)

    notifications.chat_seen(request.user, application)
    if application.messages.filter(is_read=False).exclude(author=request.user).update(is_read=True):
        # Счётчик в других вкладках и «прочитано» у собеседника обновятся сразу.
        live.send_unread(request.user)
        partner = vacancy.owner if not is_owner else application.applicant
        if partner is not None:
            live.send(partner, {'type': 'read', 'chat': application.get_chat_url()})
    partner_name = live.partner_name(application, is_owner)
    if is_owner:
        back_url, back_label = reverse('jobs:vacancy_applications', args=[vacancy.slug]), 'Отклики на вакансию'
    else:
        back_url, back_label = reverse('jobs:my_applications'), 'Мои отклики'
    chat_messages = list(application.messages.select_related('author'))
    for message in chat_messages:
        message.is_mine = message.author_id == request.user.pk
    return render(request, 'jobs/application_chat.html', {
        'application': application,
        'vacancy': vacancy,
        'chat_messages': chat_messages,
        'form': form,
        'is_owner': is_owner,
        'partner_name': partner_name,
        'back_url': back_url,
        'back_label': back_label,
    })


def unread_messages_filter(user):
    return Count('messages', filter=Q(messages__is_read=False) & ~Q(messages__author=user))


@login_required
def conversations(request):
    """Все переписки пользователя: свежие сверху, с последним сообщением и числом новых."""
    last = Message.objects.filter(application=OuterRef('pk')).order_by('-created_at')
    items = (
        Application.objects.filter(Q(applicant=request.user) | Q(vacancy__owner=request.user))
        .select_related('vacancy', 'applicant')
        .annotate(
            unread_count=unread_messages_filter(request.user),
            last_activity=Coalesce(Max('messages__created_at'), 'created_at'),
            last_text=Subquery(last.values('text')[:1]),
            last_author_id=Subquery(last.values('author_id')[:1]),
        )
        .order_by('-last_activity')
    )
    return render(request, 'jobs/conversations.html', {'conversations': items})


@login_required
def my_applications(request):
    applications = request.user.applications.select_related(
        'vacancy', 'vacancy__category', 'vacancy__owner__profile', 'applicant',
    ).annotate(
        message_count=Count('messages'), unread_count=unread_messages_filter(request.user),
    )
    return render(request, 'jobs/my_applications.html', {
        'applications': applications,
        'reviewed_ids': set(request.user.reviews_written.values_list('organization_id', flat=True)),
        'invited': Application.Status.INVITED,
    })


@login_required
@require_POST
def favorite_toggle(request, slug):
    """Добавляет или убирает вакансию из избранного.

    С action=add только добавляет (для карточек подбора). Запрос с
    Accept: application/json получает ответ JSON вместо перенаправления.
    """
    vacancy = get_object_or_404(Vacancy.objects.published(), slug=slug)
    favorite, created = Favorite.objects.get_or_create(user=request.user, vacancy=vacancy)
    removed = not created and request.POST.get('action') != 'add'
    if removed:
        favorite.delete()
    if 'application/json' in request.headers.get('Accept', ''):
        return JsonResponse({'favorite': not removed, 'count': request.user.favorites.count()})
    if created:
        messages.success(request, f'«{vacancy.title}» добавлена в избранное.')
    elif removed:
        messages.info(request, f'«{vacancy.title}» убрана из избранного.')
    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
        return redirect(next_url)
    return redirect(vacancy)


def favorite_vacancies(user):
    """Опубликованные избранные вакансии, сначала добавленные последними."""
    return user.favorites.filter(
        vacancy__status=Vacancy.Status.PUBLISHED,
    ).select_related('vacancy', 'vacancy__category', 'vacancy__owner__profile')


@login_required
def favorites(request):
    return render(request, 'jobs/favorites.html', {
        'vacancies': [item.vacancy for item in favorite_vacancies(request.user)],
        'max_compared': MAX_COMPARED,
    })


@login_required
@require_POST
def favorites_remove(request):
    removed, _ = request.user.favorites.filter(vacancy__slug__in=request.POST.getlist('vacancy')).delete()
    if removed:
        messages.success(request, f'Убрано из избранного: {removed}.')
    else:
        messages.info(request, 'Отметьте вакансии, которые хотите убрать из избранного.')
    return redirect('jobs:favorites')


@login_required
def favorites_compare(request):
    if request.method == 'POST':
        # Форма «Избранного» общая для сравнения и удаления, поэтому POST;
        # переадресуем на GET, чтобы страницу сравнения можно было обновлять.
        query = urlencode([('vacancy', slug) for slug in request.POST.getlist('vacancy')])
        return redirect(f'{reverse("jobs:favorites_compare")}?{query}' if query else 'jobs:favorites_compare')
    items = favorite_vacancies(request.user)
    slugs = request.GET.getlist('vacancy')
    if slugs:
        items = items.filter(vacancy__slug__in=slugs)
        selected = items.count()
        if selected > MAX_COMPARED:  # например, после «Выделить все»
            messages.info(request, f'Отмечено {selected}, а в одну таблицу помещается {MAX_COMPARED}: '
                                   f'сравниваем первые {MAX_COMPARED} по порядку в избранном.')
    vacancies = [item.vacancy for item in items[:MAX_COMPARED]]
    if len(vacancies) < 2:
        messages.info(request, 'Для сравнения добавьте в избранное хотя бы две вакансии и отметьте их.')
        return redirect('jobs:favorites')
    return render(request, 'jobs/favorites_compare.html', {'comparison': compare_vacancies(vacancies)})


class FeedbackView(SuccessMessageMixin, CreateView):
    form_class = FeedbackForm
    template_name = 'jobs/feedback.html'
    success_url = reverse_lazy('jobs:home')
    success_message = 'Сообщение отправлено. Мы ответим на указанную почту.'

    def get_initial(self):
        if self.request.user.is_authenticated:
            return {'email': self.request.user.email}
        return {}

    def form_valid(self, form):
        if self.request.user.is_authenticated:
            form.instance.user = self.request.user
        return super().form_valid(form)


def csrf_failure(request, reason=''):
    """Понятная страница вместо технической, когда форма отправлена с устаревшей страницы."""
    referer = request.headers.get('Referer', '')
    if not url_has_allowed_host_and_scheme(referer, {request.get_host()}, request.is_secure()):
        referer = reverse('jobs:home')
    return render(request, '403_csrf.html', {'back_url': referer}, status=403)


def about(request):
    return render(request, 'jobs/about.html')


def privacy(request):
    return render(request, 'jobs/privacy.html')
