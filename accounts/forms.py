from django import forms
from django.contrib.auth.forms import PasswordResetForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Profile, validate_inn


class OrganizationFieldsMixin:
    """Название и ИНН обязательны, только если выбран тип «Организация»."""

    def clean_inn(self):
        inn = ''.join(self.cleaned_data.get('inn', '').split())
        if inn:
            validate_inn(inn)
        return inn

    def clean_organization_fields(self, cleaned_data, is_organization):
        if is_organization:
            if not cleaned_data.get('organization_name', '').strip():
                self.add_error('organization_name', 'Укажите название организации.')
            if not cleaned_data.get('inn') and 'inn' not in self.errors:
                self.add_error('inn', 'Укажите ИНН организации.')
        return cleaned_data


class OwnPasswordResetForm(PasswordResetForm):
    """Восстановление пароля для вошедшего: ссылка уходит только на почту его учётной записи."""

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        del self.fields['email']

    def clean(self):
        if not self.user.email:
            raise forms.ValidationError('В профиле не указана почта — добавьте её, чтобы получить ссылку.')
        self.cleaned_data['email'] = self.user.email
        return self.cleaned_data

    def get_users(self, email):
        if self.user.is_active and self.user.has_usable_password():
            yield self.user


class RegisterForm(OrganizationFieldsMixin, UserCreationForm):
    account_type = forms.ChoiceField(
        label='Кто вы?', choices=Profile.AccountType.choices, initial=Profile.AccountType.SEEKER,
        widget=forms.RadioSelect,
        help_text='Размещать вакансии могут только организации.',
    )
    organization_name = forms.CharField(
        label='Название организации', max_length=200, required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Например, ООО «Ромашка»'}),
    )
    inn = forms.CharField(
        label='ИНН организации', max_length=14, required=False,
        help_text='10 цифр для организации, 12 — для ИП.',
        widget=forms.TextInput(attrs={'inputmode': 'numeric'}),
    )
    email = forms.EmailField(label='Электронная почта')
    first_name = forms.CharField(label='Имя', max_length=150)
    last_name = forms.CharField(label='Фамилия', max_length=150, required=False)
    personal_data_consent = forms.BooleanField(
        label='Я соглашаюсь на обработку персональных данных',
        error_messages={'required': 'Без согласия на обработку персональных данных зарегистрироваться нельзя.'},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'first_name', 'last_name')

    field_order = ['account_type', 'organization_name', 'inn', 'username', 'email', 'first_name', 'last_name']

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Пользователь с такой почтой уже зарегистрирован.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        is_org = cleaned_data.get('account_type') == Profile.AccountType.ORGANIZATION
        return self.clean_organization_fields(cleaned_data, is_org)

    def save_profile(self, user):
        is_org = self.cleaned_data['account_type'] == Profile.AccountType.ORGANIZATION
        return Profile.objects.create(
            user=user,
            account_type=self.cleaned_data['account_type'],
            organization_name=self.cleaned_data['organization_name'].strip() if is_org else '',
            inn=self.cleaned_data['inn'] if is_org else '',
        )


class PasswordCheckForm(forms.Form):
    """Первый шаг смены пароля: проверка, что человек знает текущий пароль."""

    current_password = forms.CharField(
        label='Текущий пароль', strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password', 'autofocus': True}),
    )


class CityForm(forms.Form):
    """Город пользователя из окна в шапке. Пустое значение — сбросить город."""

    city = forms.CharField(label='Ваш город', max_length=100, required=False)

    def clean_city(self):
        # «  казань » → «Казань»: так город одинаково выглядит в шапке, как бы его ни ввели.
        city = ' '.join(self.cleaned_data['city'].split())
        return city[:1].upper() + city[1:]


class AccountDeleteForm(forms.Form):
    """Подтверждение удаления: код из письма (или пароль, если почты нет) и согласие."""

    code = forms.CharField(
        label='Код из письма', max_length=6, required=False,
        widget=forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'one-time-code', 'placeholder': '6 цифр'}),
    )
    password = forms.CharField(
        label='Текущий пароль', required=False, strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}),
    )
    agree = forms.BooleanField(
        label='Я понимаю, что удаление необратимо и все мои данные будут стёрты',
        error_messages={'required': 'Подтвердите, что понимаете последствия удаления.'},
    )

    def __init__(self, *args, by_email=True, **kwargs):
        super().__init__(*args, **kwargs)
        del self.fields['password' if by_email else 'code']


class OrganizationEditForm(OrganizationFieldsMixin, forms.ModelForm):
    """Данные организации в профиле. Тип учётной записи меняет только администратор."""

    class Meta:
        model = Profile
        fields = ['organization_name', 'inn']
        widgets = {'inn': forms.TextInput(attrs={'inputmode': 'numeric'})}

    def clean(self):
        return self.clean_organization_fields(super().clean(), True)


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']
        labels = {'email': 'Электронная почта'}

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Эта почта уже используется другим пользователем.')
        return email
