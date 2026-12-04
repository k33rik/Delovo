import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse

from .slugs import unique_slug

SLUG_HELP = 'Часть адреса страницы латиницей. Заполняется сам при создании; после публикации лучше не менять — старые ссылки перестанут работать.'

phone_validator = RegexValidator(
    regex=r'^\+?[0-9\s\-()]{10,20}$',
    message='Введите номер телефона, например +7 900 123-45-67.',
)


def normalize(text):
    """Приводит текст к виду для поиска.

    SQLite сравнивает без учёта регистра только латиницу, поэтому
    кириллицу переводим в нижний регистр сами и заменяем «ё» на «е».
    """
    return ' '.join((text or '').lower().replace('ё', 'е').split())


def search_words(text):
    """Слова для поиска без знаков препинания: «Продавец-консультант» → ['продавец', 'консультант']."""
    return re.findall(r'\w+', normalize(text))


def build_search_index(*texts):
    """Индекс вида « слово слово …»: пробел перед каждым словом позволяет искать по началу слова
    (`search_index__contains=' водитель'`), и «водитель» не находит «руководителя»."""
    return ''.join(f' {word}' for text in texts for word in search_words(text))


class Category(models.Model):
    title = models.CharField('Название', max_length=100, unique=True)
    slug = models.SlugField('Адрес', max_length=110, unique=True, blank=True, help_text=SLUG_HELP)
    description = models.CharField('Краткое описание', max_length=255, blank=True)
    order = models.PositiveSmallIntegerField('Порядок вывода', default=0)

    class Meta:
        ordering = ['order', 'title']
        verbose_name = 'сфера деятельности'
        verbose_name_plural = 'сферы деятельности'

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Category.objects, self.title, 'sfera', 110, self.pk)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return f"{reverse('jobs:vacancy_list')}?category={self.slug}"


class VacancyQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Vacancy.Status.PUBLISHED)


class Vacancy(models.Model):
    class Status(models.TextChoices):
        MODERATION = 'moderation', 'На проверке'
        PUBLISHED = 'published', 'Опубликована'
        REJECTED = 'rejected', 'Отклонена'
        ARCHIVED = 'archived', 'В архиве'

    class Employment(models.TextChoices):
        FULL = 'full', 'Полная занятость'
        PART = 'part', 'Частичная занятость'
        PROJECT = 'project', 'Проектная работа'
        ROTATION = 'rotation', 'Вахта'
        INTERNSHIP = 'internship', 'Стажировка'

    class Schedule(models.TextChoices):
        FULL_DAY = 'full_day', 'Полный день'
        SHIFTS = 'shifts', 'Сменный график'
        FLEXIBLE = 'flexible', 'Гибкий график'
        REMOTE = 'remote', 'Удалённая работа'

    class Experience(models.TextChoices):
        NONE = 'none', 'Без опыта'
        ONE_TO_THREE = '1-3', 'От 1 до 3 лет'
        THREE_TO_SIX = '3-6', 'От 3 до 6 лет'
        MORE_THAN_SIX = '6+', 'Более 6 лет'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='vacancies', verbose_name='Работодатель',
        null=True, blank=True,
        help_text='Организация, разместившая вакансию.',
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT,
        related_name='vacancies', verbose_name='Сфера деятельности',
    )
    title = models.CharField('Должность', max_length=200)
    slug = models.SlugField('Адрес', max_length=140, unique=True, blank=True, help_text=SLUG_HELP)
    company_name = models.CharField('Компания или имя работодателя', max_length=200)
    city = models.CharField('Город', max_length=100)
    employment = models.CharField(
        'Занятость', max_length=20, choices=Employment.choices, default=Employment.FULL,
    )
    schedule = models.CharField(
        'График', max_length=20, choices=Schedule.choices, default=Schedule.FULL_DAY,
    )
    experience = models.CharField(
        'Опыт работы', max_length=10, choices=Experience.choices, default=Experience.NONE,
    )
    salary_from = models.PositiveIntegerField('Зарплата от, ₽', null=True, blank=True)
    salary_to = models.PositiveIntegerField('Зарплата до, ₽', null=True, blank=True)
    description = models.TextField('Обязанности, требования и условия')
    contact_email = models.EmailField('Электронная почта для связи', blank=True)
    contact_phone = models.CharField(
        'Телефон для связи', max_length=20, blank=True, validators=[phone_validator],
    )
    status = models.CharField(
        'Статус', max_length=20, choices=Status.choices, default=Status.MODERATION,
    )
    moderator_comment = models.TextField(
        'Комментарий модератора', blank=True,
        help_text='Работодатель увидит его, если вакансия отклонена.',
    )
    views_count = models.PositiveIntegerField('Просмотры', default=0, editable=False)
    search_index = models.TextField(editable=False, blank=True)
    city_key = models.CharField(max_length=100, editable=False, blank=True)
    created_at = models.DateTimeField('Создана', auto_now_add=True)
    updated_at = models.DateTimeField('Изменена', auto_now=True)

    objects = VacancyQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'вакансия'
        verbose_name_plural = 'вакансии'

    def __str__(self):
        return f'{self.title} — {self.company_name}'

    def clean(self):
        if self.salary_from and self.salary_to and self.salary_from > self.salary_to:
            raise ValidationError({'salary_to': 'Верхняя граница зарплаты не может быть меньше нижней.'})

    def save(self, *args, **kwargs):
        self.search_index = build_search_index(self.title, self.company_name, self.city, self.description)
        self.city_key = normalize(self.city)
        if not self.slug:
            self.slug = unique_slug(Vacancy.objects, f'{self.title} {self.city}', 'vacancy', 140, self.pk)
        update_fields = kwargs.get('update_fields')
        if update_fields is not None:
            kwargs['update_fields'] = set(update_fields) | {'search_index', 'city_key', 'slug'}
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('jobs:vacancy_detail', args=[self.slug])

    @property
    def employer_url(self):
        """Страница организации-владельца (пусто, если владельца нет).

        Чтобы не было лишних запросов, в списках выбирать с select_related('owner__profile').
        """
        profile = getattr(self.owner, 'profile', None) if self.owner_id else None
        return profile.get_absolute_url() if profile and profile.slug else ''

    @property
    def is_published(self):
        return self.status == self.Status.PUBLISHED

    @property
    def salary_display(self):
        def fmt(number):
            return f'{number:,}'.replace(',', '\u00a0')

        if self.salary_from and self.salary_to:
            return f'{fmt(self.salary_from)}–{fmt(self.salary_to)} ₽'
        if self.salary_from:
            return f'от {fmt(self.salary_from)} ₽'
        if self.salary_to:
            return f'до {fmt(self.salary_to)} ₽'
        return 'Зарплата по договорённости'

    @property
    def status_css(self):
        return {
            self.Status.MODERATION: 'text-bg-warning',
            self.Status.PUBLISHED: 'text-bg-success',
            self.Status.REJECTED: 'text-bg-danger',
            self.Status.ARCHIVED: 'text-bg-secondary',
        }.get(self.status, 'text-bg-light')


class Resume(models.Model):
    """Резюме соискателя. Прикладывается к откликам, работодатель видит актуальную версию."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='resume', verbose_name='Соискатель',
    )
    position = models.CharField('Желаемая должность', max_length=200)
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='resumes', verbose_name='Сфера деятельности',
    )
    city = models.CharField('Город', max_length=100)
    salary_expected = models.PositiveIntegerField('Желаемая зарплата, ₽', null=True, blank=True)
    experience = models.CharField(
        'Опыт работы', max_length=10, choices=Vacancy.Experience.choices, default=Vacancy.Experience.NONE,
    )
    phone = models.CharField('Телефон', max_length=20, blank=True, validators=[phone_validator])
    skills = models.TextField('Навыки', blank=True, help_text='Например: 1С, права категории B, английский язык.')
    work_history = models.TextField(
        'Опыт работы по местам', blank=True,
        help_text='Где и кем работали, в какие годы, чем занимались.',
    )
    education = models.TextField('Образование', blank=True, help_text='Учебное заведение, специальность, год окончания.')
    about = models.TextField('О себе', blank=True)
    is_active = models.BooleanField(
        'Ищу работу', default=True,
        help_text='Если выключено, резюме приостановлено: его не видят работодатели и нельзя приложить к отклику.',
    )
    updated_at = models.DateTimeField('Обновлено', auto_now=True)

    class Meta:
        verbose_name = 'резюме'
        verbose_name_plural = 'резюме'

    def __str__(self):
        return f'{self.position} — {self.user}'

    @property
    def salary_display(self):
        if not self.salary_expected:
            return 'Зарплата не указана'
        return 'от ' + f'{self.salary_expected:,}'.replace(',', ' ') + ' ₽'


class Application(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Новый'
        VIEWED = 'viewed', 'Просмотрен'
        INVITED = 'invited', 'Приглашение на собеседование'
        REJECTED = 'rejected', 'Отказ'

    vacancy = models.ForeignKey(
        Vacancy, on_delete=models.CASCADE,
        related_name='applications', verbose_name='Вакансия',
    )
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='applications', verbose_name='Соискатель',
    )
    phone = models.CharField('Телефон', max_length=20, validators=[phone_validator])
    resume = models.ForeignKey(
        Resume, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='applications', verbose_name='Резюме',
    )
    cover_letter = models.TextField(
        'Сопроводительное письмо', blank=True,
        help_text='Коротко расскажите об опыте и о том, почему вам интересна эта работа.',
    )
    status = models.CharField('Статус', max_length=20, choices=Status.choices, default=Status.NEW)
    slug = models.SlugField(
        'Адрес переписки', max_length=110, blank=True,
        help_text='Латиницей из имени соискателя, уникален в пределах вакансии. Заполняется сам.',
    )
    created_at = models.DateTimeField('Отправлен', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'отклик'
        verbose_name_plural = 'отклики'
        constraints = [
            models.UniqueConstraint(
                fields=['vacancy', 'applicant'], name='unique_application_per_vacancy',
            ),
            models.UniqueConstraint(fields=['vacancy', 'slug'], name='unique_application_slug_per_vacancy'),
        ]

    def __str__(self):
        return f'{self.applicant} → {self.vacancy}'

    def save(self, *args, **kwargs):
        if not self.slug:
            # Из имени, а не из логина: логином бывает почта или кириллица, им не место в адресе.
            self.slug = unique_slug(
                Application.objects.filter(vacancy_id=self.vacancy_id),
                self.applicant.get_full_name(), 'soiskatel', 110, self.pk,
            )
        super().save(*args, **kwargs)

    def get_chat_url(self):
        """Переписка: слаг вакансии + слаг соискателя внутри этой вакансии."""
        return reverse('jobs:application_chat', args=[self.vacancy.slug, self.slug])

    def get_status_url(self):
        return reverse('jobs:application_status', args=[self.vacancy.slug, self.slug])

    @property
    def status_css(self):
        return {
            self.Status.NEW: 'text-bg-primary',
            self.Status.VIEWED: 'text-bg-light',
            self.Status.INVITED: 'text-bg-success',
            self.Status.REJECTED: 'text-bg-secondary',
        }.get(self.status, 'text-bg-light')


class Message(models.Model):
    """Сообщение в переписке по отклику между соискателем и организацией."""

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE,
        related_name='messages', verbose_name='Отклик',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='sent_messages', verbose_name='Автор',
    )
    text = models.TextField('Сообщение', max_length=2000)
    is_read = models.BooleanField('Прочитано получателем', default=False)
    created_at = models.DateTimeField('Отправлено', auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'сообщение'
        verbose_name_plural = 'сообщения'

    def __str__(self):
        return f'{self.author}: {self.text[:50]}'


class Review(models.Model):
    """Отзыв соискателя о работодателе. Оставить можно, только если работодатель
    пригласил соискателя на собеседование, — это отсекает накрутку."""

    RATING_CHOICES = [(value, f'{value} из 5') for value in range(5, 0, -1)]

    organization = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='reviews_received', verbose_name='Организация',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='reviews_written', verbose_name='Автор',
    )
    rating = models.PositiveSmallIntegerField('Оценка', choices=RATING_CHOICES)
    text = models.TextField(
        'Отзыв', max_length=3000,
        help_text='Как прошло собеседование, насколько условия совпали с вакансией, что понравилось и что нет.',
    )
    reply = models.TextField('Ответ организации', max_length=3000, blank=True)
    replied_at = models.DateTimeField('Дата ответа', null=True, blank=True)
    is_hidden = models.BooleanField(
        'Скрыт модератором', default=False,
        help_text='Скрытый отзыв не показывается на сайте и не учитывается в средней оценке.',
    )
    created_at = models.DateTimeField('Создан', auto_now_add=True)
    updated_at = models.DateTimeField('Изменён', auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'отзыв о работодателе'
        verbose_name_plural = 'отзывы о работодателях'
        constraints = [
            models.UniqueConstraint(fields=['organization', 'author'], name='unique_review_per_author'),
        ]

    def __str__(self):
        return f'{self.author} → {self.organization}: {self.rating}/5'


class Favorite(models.Model):
    """Вакансия, которую соискатель отметил как понравившуюся."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='favorites', verbose_name='Пользователь',
    )
    vacancy = models.ForeignKey(
        Vacancy, on_delete=models.CASCADE,
        related_name='favorites', verbose_name='Вакансия',
    )
    created_at = models.DateTimeField('Добавлена', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'избранная вакансия'
        verbose_name_plural = 'избранные вакансии'
        constraints = [
            models.UniqueConstraint(fields=['user', 'vacancy'], name='unique_favorite_per_user'),
        ]

    def __str__(self):
        return f'{self.user} ♥ {self.vacancy}'


class Notification(models.Model):
    """Уведомление на сайте: о новом отклике, смене статуса отклика, итогах модерации."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='notifications', verbose_name='Получатель',
    )
    text = models.CharField('Текст', max_length=300)
    url = models.CharField('Ссылка', max_length=300, blank=True)
    is_read = models.BooleanField('Прочитано', default=False)
    created_at = models.DateTimeField('Создано', auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'уведомление'
        verbose_name_plural = 'уведомления'

    def __str__(self):
        return self.text


class Feedback(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, verbose_name='Пользователь',
    )
    email = models.EmailField('Электронная почта для ответа')
    subject = models.CharField('Тема', max_length=200)
    text = models.TextField('Сообщение')
    is_resolved = models.BooleanField('Решено', default=False)
    created_at = models.DateTimeField('Получено', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'обращение'
        verbose_name_plural = 'обращения'

    def __str__(self):
        return self.subject
