from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'Делово — управление сайтом'
admin.site.site_title = 'Делово'
admin.site.index_title = 'Модерация и справочники'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('', include('jobs.urls')),
]
