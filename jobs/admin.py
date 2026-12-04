from django.contrib import admin, messages

from . import notifications
from .models import Application, Category, Favorite, Feedback, Message, Notification, Resume, Review, Vacancy


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('title', 'slug', 'order', 'description')
    list_editable = ('order',)
    search_fields = ('title',)


@admin.register(Vacancy)
class VacancyAdmin(admin.ModelAdmin):
    list_display = ('title', 'company_name', 'city', 'category', 'status', 'owner', 'created_at')
    list_filter = ('status', 'category', 'employment', 'schedule', 'experience')
    search_fields = ('title', 'company_name', 'city', 'owner__username', 'owner__email')
    list_select_related = ('category', 'owner')
    readonly_fields = ('created_at', 'updated_at')
    autocomplete_fields = ('owner',)
    actions = ('publish', 'reject', 'archive')
    fieldsets = (
        ('Вакансия', {'fields': ('title', 'slug', 'category', 'company_name', 'city', 'description')}),
        ('Условия', {'fields': ('employment', 'schedule', 'experience', 'salary_from', 'salary_to')}),
        ('Контакты', {'fields': ('owner', 'contact_email', 'contact_phone')}),
        ('Модерация', {'fields': ('status', 'moderator_comment', 'created_at', 'updated_at')}),
    )

    def _set_status(self, request, queryset, status, text):
        changed = list(queryset.exclude(status=status).select_related('owner'))
        count = queryset.update(status=status)
        for vacancy in changed:
            vacancy.status = status
            notifications.vacancy_moderated(vacancy, request)
        self.message_user(request, f'{text}: {count}.', messages.SUCCESS)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and 'status' in form.changed_data:
            notifications.vacancy_moderated(obj, request)

    @admin.action(description='Опубликовать выбранные вакансии')
    def publish(self, request, queryset):
        self._set_status(request, queryset, Vacancy.Status.PUBLISHED, 'Опубликовано вакансий')

    @admin.action(description='Отклонить выбранные вакансии')
    def reject(self, request, queryset):
        self._set_status(request, queryset, Vacancy.Status.REJECTED, 'Отклонено вакансий')

    @admin.action(description='Перенести в архив')
    def archive(self, request, queryset):
        self._set_status(request, queryset, Vacancy.Status.ARCHIVED, 'Перенесено в архив')


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('vacancy', 'applicant', 'phone', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('vacancy__title', 'applicant__username', 'applicant__email', 'phone')
    list_select_related = ('vacancy', 'applicant')


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ('position', 'user', 'city', 'category', 'experience', 'is_active', 'updated_at')
    list_filter = ('is_active', 'experience', 'category')
    search_fields = ('position', 'user__username', 'user__email', 'city', 'skills')
    list_select_related = ('user', 'category')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('organization', 'author', 'rating', 'is_hidden', 'created_at')
    list_filter = ('is_hidden', 'rating')
    list_editable = ('is_hidden',)
    search_fields = ('text', 'author__username', 'organization__username', 'organization__profile__organization_name')
    list_select_related = ('organization', 'author')
    actions = ('hide', 'show')

    @admin.action(description='Скрыть выбранные отзывы')
    def hide(self, request, queryset):
        self.message_user(request, f'Скрыто отзывов: {queryset.update(is_hidden=True)}.', messages.SUCCESS)

    @admin.action(description='Показать выбранные отзывы')
    def show(self, request, queryset):
        self.message_user(request, f'Показано отзывов: {queryset.update(is_hidden=False)}.', messages.SUCCESS)


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('application', 'author', 'created_at', 'is_read')
    list_filter = ('is_read',)
    search_fields = ('text', 'author__username', 'application__vacancy__title')
    list_select_related = ('application__vacancy', 'application__applicant', 'author')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('text', 'user', 'is_read', 'created_at')
    list_filter = ('is_read',)
    search_fields = ('text', 'user__username')
    list_select_related = ('user',)


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ('vacancy', 'user', 'created_at')
    search_fields = ('vacancy__title', 'user__username', 'user__email')
    list_select_related = ('vacancy', 'user')


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('subject', 'email', 'user', 'is_resolved', 'created_at')
    list_filter = ('is_resolved',)
    list_editable = ('is_resolved',)
    search_fields = ('subject', 'email', 'text')
