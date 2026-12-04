from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse

from jobs.slugs import unique_slug


def validate_inn(value):
    """Проверяет ИНН организации (10 цифр) или ИП (12 цифр) по контрольным цифрам."""
    if not value.isdigit() or len(value) not in (10, 12):
        raise ValidationError('ИНН состоит из 10 цифр (организация) или 12 цифр (ИП).')
    digits = [int(ch) for ch in value]

    def check(weights):
        return sum(w * d for w, d in zip(weights, digits)) % 11 % 10

    if len(digits) == 10:
        valid = check([2, 4, 10, 3, 5, 9, 4, 6, 8]) == digits[9]
    else:
        valid = (check([7, 2, 4, 10, 3, 5, 9, 4, 6, 8]) == digits[10]
                 and check([3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]) == digits[11])
    if not valid:
        raise ValidationError('Проверьте ИНН: контрольные цифры не совпадают.')


class Profile(models.Model):
    """Тип учётной записи. Размещать вакансии могут только организации."""

    class AccountType(models.TextChoices):
        SEEKER = 'seeker', 'Соискатель'
        ORGANIZATION = 'organization', 'Организация'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='profile', verbose_name='Пользователь',
    )
    account_type = models.CharField(
        'Тип учётной записи', max_length=20, choices=AccountType.choices, default=AccountType.SEEKER,
    )
    organization_name = models.CharField('Название организации', max_length=200, blank=True)
    inn = models.CharField('ИНН', max_length=12, blank=True, validators=[validate_inn])
    slug = models.SlugField(
        'Адрес страницы организации', max_length=110, unique=True, null=True, blank=True,
        help_text='Латиницей, заполняется сам из названия; только у организаций. После публикации лучше не менять.',
    )
    city = models.CharField(
        'Мой город', max_length=100, blank=True,
        help_text='Вакансии этого города показываются первыми. Выбирается кнопкой в шапке сайта.',
    )

    class Meta:
        verbose_name = 'профиль'
        verbose_name_plural = 'профили'

    def __str__(self):
        return f'{self.user} — {self.get_account_type_display().lower()}'

    def save(self, *args, **kwargs):
        if self.is_organization and not self.slug:
            self.slug = unique_slug(
                Profile.objects, self.organization_name or self.user.username, 'organization', 110, self.pk,
            )
        elif not self.slug:
            self.slug = None  # пустая строка нарушила бы уникальность у соискателей
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('jobs:organization', args=[self.slug])

    def clean(self):
        if self.account_type == self.AccountType.ORGANIZATION:
            errors = {}
            if not self.organization_name.strip():
                errors['organization_name'] = 'Укажите название организации.'
            if not self.inn:
                errors['inn'] = 'Укажите ИНН организации.'
            if errors:
                raise ValidationError(errors)

    @property
    def is_organization(self):
        return self.account_type == self.AccountType.ORGANIZATION


def is_organization(user):
    """Может ли пользователь размещать вакансии. Без профиля — соискатель."""
    if not user.is_authenticated:
        return False
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.is_organization)


def user_city(user):
    """Город, выбранный пользователем в шапке; у гостя и без профиля — пустая строка."""
    if not user.is_authenticated:
        return ''
    profile = getattr(user, 'profile', None)
    return profile.city if profile else ''


class PersonalDataConsent(models.Model):
    """Факт согласия на обработку персональных данных (152-ФЗ)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='personal_data_consent', verbose_name='Пользователь',
    )
    accepted_at = models.DateTimeField('Дата согласия', auto_now_add=True)
    ip_address = models.GenericIPAddressField('IP-адрес', null=True, blank=True)

    class Meta:
        verbose_name = 'согласие на обработку данных'
        verbose_name_plural = 'согласия на обработку данных'

    def __str__(self):
        return f'{self.user} — {self.accepted_at:%d.%m.%Y}'
