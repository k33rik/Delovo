"""ASGI: обычные страницы — Django, вебсокеты (/ws/…) — Channels. Его же запускает runserver (daphne)."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

# Сначала настраиваем Django, потом импортируем то, что обращается к моделям.
django_application = get_asgi_application()

from channels.auth import AuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402

from jobs.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter({
    'http': django_application,
    # Подключаться можно только со страниц самого сайта (ALLOWED_HOSTS), с сессией вошедшего пользователя.
    'websocket': AllowedHostsOriginValidator(AuthMiddlewareStack(URLRouter(websocket_urlpatterns))),
})
