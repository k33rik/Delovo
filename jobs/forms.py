import re

from django import forms

from .matching import INTERESTS
from .models import Application, Category, Feedback, Message, Resume, Review, Vacancy


PHONE_WIDGET_ATTRS = {
    'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel',
    'placeholder': '+7 999 888 77 66', 'data-phone-mask': '',
}
PHONE_ERROR = 'Введите номер полностью, например +7 999 888 77 66.'


def clean_optional_phone(raw):
    """Необязательный телефон: пусто или «+7» — без номера, иначе «+7 999 888 77 66»."""
    raw = (raw or '').strip()
    if raw in ('', '+7'):
        return ''
    phone = format_ru_phone(raw)
    if phone is None:
        raise forms.ValidationError(PHONE_ERROR)
    return phone


class VacancyForm(forms.ModelForm):
    class Meta:
        model = Vacancy
        fields = [
            'title', 'category', 'company_name', 'city',
            'employment', 'schedule', 'experience',
            'salary_from', 'salary_to', 'description',
            'contact_email', 'contact_phone',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 10}),
            'title': forms.TextInput(attrs={'placeholder': 'Например, продавец-консультант'}),
            'city': forms.TextInput(attrs={'placeholder': 'Например, Казань'}),
            'contact_phone': forms.TextInput(attrs=PHONE_WIDGET_ATTRS),
        }
        help_texts = {
            'salary_from': 'Оставьте пустым, если зарплата обсуждается.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contact_email'].required = True
        self.fields['contact_phone'].initial = '+7 '

    def clean_contact_phone(self):
        return clean_optional_phone(self.cleaned_data.get('contact_phone'))


def format_ru_phone(value):
    """«8 (999) 888-77-66» → «+7 999 888 77 66». None, если цифр не 10 после кода страны."""
    value = (value or '').strip()
    digits = re.sub(r'\D', '', value)
    if value.startswith('+7'):
        digits = digits[1:]
    # Номер целиком с 8 или 7 впереди, в том числе вставленный после «+7 ».
    if len(digits) == 11 and digits[0] in '78':
        digits = digits[1:]
    if len(digits) != 10:
        return None
    return f'+7 {digits[:3]} {digits[3:6]} {digits[6:8]} {digits[8:]}'


class ApplicationForm(forms.ModelForm):
    attach_resume = forms.BooleanField(label='Приложить моё резюме', required=False, initial=True)

    class Meta:
        model = Application
        fields = ['phone', 'attach_resume', 'cover_letter']
        widgets = {
            'phone': forms.TextInput(attrs=PHONE_WIDGET_ATTRS),
            'cover_letter': forms.Textarea(attrs={'rows': 6}),
        }

    def __init__(self, *args, resume=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.resume = resume
        # Код страны подставлен заранее: соискателю остаётся ввести сам номер.
        self.fields['phone'].initial = (resume.phone if resume and resume.phone else '+7 ')
        if resume:
            self.fields['attach_resume'].help_text = f'Работодатель увидит резюме «{resume.position}».'
            self.fields['cover_letter'].help_text = 'Необязательно, если прикладываете резюме.'
        else:
            del self.fields['attach_resume']

    def clean_phone(self):
        phone = format_ru_phone(self.cleaned_data['phone'])
        if phone is None:
            raise forms.ValidationError(PHONE_ERROR)
        return phone

    def clean(self):
        cleaned_data = super().clean()
        with_resume = bool(self.resume and cleaned_data.get('attach_resume'))
        if not with_resume and not cleaned_data.get('cover_letter', '').strip():
            self.add_error('cover_letter', 'Напишите сопроводительное письмо или приложите резюме.')
        self.instance.resume = self.resume if with_resume else None
        return cleaned_data


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['text']
        labels = {'text': 'Ваше сообщение'}
        widgets = {'text': forms.Textarea(attrs={
            'rows': 3, 'maxlength': 2000, 'placeholder': 'Напишите сообщение…',
        })}

    def clean_text(self):
        text = self.cleaned_data['text'].strip()
        if not text:
            raise forms.ValidationError('Напишите текст сообщения.')
        return text


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'text']
        labels = {'rating': 'Ваша оценка работодателю'}
        widgets = {
            'rating': forms.RadioSelect,
            'text': forms.Textarea(attrs={'rows': 6, 'maxlength': 3000}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Без пустого пункта «— Выберите из списка —», который Django добавляет к полям с вариантами.
        self.fields['rating'].choices = Review.RATING_CHOICES
        self.fields['rating'].error_messages['required'] = 'Поставьте оценку от 1 до 5.'

    def clean_text(self):
        text = self.cleaned_data['text'].strip()
        if len(text) < 20:
            raise forms.ValidationError('Напишите хотя бы пару предложений — от 20 символов.')
        return text


class ReviewReplyForm(forms.Form):
    reply = forms.CharField(
        label='Ответ организации', max_length=3000,
        widget=forms.Textarea(attrs={'rows': 3, 'maxlength': 3000, 'placeholder': 'Поблагодарите за отзыв или поясните ситуацию'}),
    )

    def clean_reply(self):
        reply = self.cleaned_data['reply'].strip()
        if not reply:
            raise forms.ValidationError('Напишите текст ответа.')
        return reply


class ResumeForm(forms.ModelForm):
    class Meta:
        model = Resume
        fields = [
            'position', 'category', 'city', 'salary_expected', 'experience', 'phone',
            'skills', 'work_history', 'education', 'about',
        ]
        widgets = {
            'position': forms.TextInput(attrs={'placeholder': 'Например, продавец-консультант'}),
            'city': forms.TextInput(attrs={'placeholder': 'Например, Казань'}),
            'phone': forms.TextInput(attrs=PHONE_WIDGET_ATTRS),
            'skills': forms.Textarea(attrs={'rows': 3}),
            'work_history': forms.Textarea(attrs={'rows': 6}),
            'education': forms.Textarea(attrs={'rows': 3}),
            'about': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_phone(self):
        return clean_optional_phone(self.cleaned_data.get('phone'))


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ['email', 'subject', 'text']
        widgets = {'text': forms.Textarea(attrs={'rows': 6})}


class VacancySearchForm(forms.Form):
    q = forms.CharField(
        label='Должность или ключевое слово', required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Водитель, бухгалтер, повар…'}),
    )
    city = forms.CharField(
        label='Город', required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Любой город'}),
    )
    category = forms.ModelChoiceField(
        label='Сфера деятельности', queryset=Category.objects.all(),
        required=False, empty_label='Все сферы', to_field_name='slug',
    )
    employment = forms.ChoiceField(
        label='Занятость', required=False,
        choices=[('', 'Любая')] + Vacancy.Employment.choices,
    )
    schedule = forms.ChoiceField(
        label='График', required=False,
        choices=[('', 'Любой')] + Vacancy.Schedule.choices,
    )
    experience = forms.ChoiceField(
        label='Опыт работы', required=False,
        choices=[('', 'Не важен')] + Vacancy.Experience.choices,
    )
    salary = forms.IntegerField(label='Зарплата от, ₽', required=False, min_value=0)

    # На телефоне эти поля свёрнуты под кнопку «Ещё фильтры», видны только поиск и город.
    MORE_FIELDS = ('category', 'employment', 'schedule', 'experience', 'salary')

    def more_fields(self):
        return [self[name] for name in self.MORE_FIELDS]

    def more_filters_count(self):
        return sum(1 for name in self.MORE_FIELDS if self.data.get(name))

    def more_filters_have_errors(self):
        return any(self[name].errors for name in self.MORE_FIELDS)


class JobMatchForm(forms.Form):
    """Опросник для подбора работы. Все вопросы можно пропустить."""

    interests = forms.MultipleChoiceField(
        label='Что вам нравится делать?', required=False,
        choices=[(key, label) for key, (label, _) in INTERESTS.items()],
        widget=forms.CheckboxSelectMultiple,
    )
    categories = forms.ModelMultipleChoiceField(
        label='Уже знаете, в какой сфере хотите работать?', required=False,
        queryset=Category.objects.all(), widget=forms.CheckboxSelectMultiple, to_field_name='slug',
    )
    experience = forms.ChoiceField(
        label='Сколько у вас опыта работы?', required=False,
        choices=Vacancy.Experience.choices, initial=Vacancy.Experience.NONE,
        widget=forms.RadioSelect,
    )
    salary = forms.IntegerField(
        label='Какую зарплату хотите получать, ₽ в месяц?', required=False,
        min_value=0, max_value=10_000_000,
        widget=forms.NumberInput(attrs={'placeholder': 'Например, 50000', 'step': 1000}),
    )
    employment = forms.MultipleChoiceField(
        label='Какая занятость подходит?', required=False,
        choices=Vacancy.Employment.choices, widget=forms.CheckboxSelectMultiple,
    )
    schedule = forms.MultipleChoiceField(
        label='Какой график удобен?', required=False,
        choices=Vacancy.Schedule.choices, widget=forms.CheckboxSelectMultiple,
    )
    city = forms.CharField(
        label='В каком городе ищете работу?', required=False, max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'Например, Казань'}),
    )
    remote_ok = forms.BooleanField(label='Рассматриваю удалённую работу', required=False)
