from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from .models import PersonalDataConsent, Profile


@admin.register(PersonalDataConsent)
class PersonalDataConsentAdmin(admin.ModelAdmin):
    list_display = ('user', 'accepted_at', 'ip_address')
    search_fields = ('user__username', 'user__email')
    readonly_fields = ('user', 'accepted_at', 'ip_address')


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'account_type', 'organization_name', 'inn')
    list_filter = ('account_type',)
    search_fields = ('user__username', 'user__email', 'organization_name', 'inn')
    autocomplete_fields = ('user',)


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    verbose_name_plural = 'тип учётной записи'


admin.site.unregister(User)


@admin.register(User)
class UserWithProfileAdmin(UserAdmin):
    inlines = [ProfileInline]
