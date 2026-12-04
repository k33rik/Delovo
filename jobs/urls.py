from django.urls import path

from . import legacy, views

app_name = 'jobs'

urlpatterns = [
    path('', views.home, name='home'),
    path('vacancies/', views.vacancy_list, name='vacancy_list'),
    path('podbor/', views.job_match, name='job_match'),
    path('vacancies/new/', views.VacancyCreateView.as_view(), name='vacancy_create'),
    # Старые адреса с номерами (из писем и разосланных ссылок) переадресуют на адреса со слагом.
    # Стоят раньше адресов со слагом: слаг никогда не состоит из одних цифр.
    path('vacancies/<int:pk>/', legacy.vacancy),
    path('vacancies/<int:pk>/<path:rest>', legacy.vacancy),
    path('applications/<int:pk>/chat/', legacy.application_chat),
    path('organizations/<int:pk>/', legacy.organization),
    path('organizations/<int:pk>/<path:rest>', legacy.organization),

    path('vacancies/<slug:slug>/', views.vacancy_detail, name='vacancy_detail'),
    path('vacancies/<slug:slug>/apply/', views.vacancy_apply, name='vacancy_apply'),
    path('vacancies/<slug:slug>/edit/', views.VacancyUpdateView.as_view(), name='vacancy_update'),
    path('vacancies/<slug:slug>/archive/', views.vacancy_archive, name='vacancy_archive'),
    path('vacancies/<slug:slug>/favorite/', views.favorite_toggle, name='favorite_toggle'),
    path('vacancies/<slug:slug>/applications/', views.vacancy_applications, name='vacancy_applications'),
    path('vacancies/<slug:slug>/applications/<slug:applicant>/status/', views.application_status,
         name='application_status'),
    path('vacancies/<slug:slug>/chat/<slug:applicant>/', views.application_chat, name='application_chat'),
    path('my/vacancies/', views.my_vacancies, name='my_vacancies'),
    path('my/applications/', views.my_applications, name='my_applications'),
    path('my/resume/', views.resume_edit, name='resume'),
    path('my/resume/toggle/', views.resume_toggle, name='resume_toggle'),
    path('my/notifications/', views.notification_list, name='notifications'),
    path('my/notifications/delete/', views.notification_delete, name='notification_delete'),
    path('my/notifications/clear/', views.notifications_clear, name='notifications_clear'),
    path('my/messages/', views.conversations, name='conversations'),
    path('my/stats/', views.organization_stats, name='stats'),
    path('my/favorites/', views.favorites, name='favorites'),
    path('my/favorites/compare/', views.favorites_compare, name='favorites_compare'),
    path('my/favorites/remove/', views.favorites_remove, name='favorites_remove'),
    path('organizations/<slug:slug>/', views.organization_detail, name='organization'),
    path('organizations/<slug:slug>/reviews/', views.employer_reviews, name='employer_reviews'),
    path('organizations/<slug:slug>/reviews/my/', views.review_edit, name='review_edit'),
    path('organizations/<slug:slug>/reviews/my/delete/', views.review_delete, name='review_delete'),
    path('feedback/', views.FeedbackView.as_view(), name='feedback'),
    path('about/', views.about, name='about'),
    path('privacy/', views.privacy, name='privacy'),
]
