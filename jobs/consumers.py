"""Вебсокет /ws/live/: одно соединение на вкладку вошедшего пользователя. Логика событий — jobs/live.py."""
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from . import live


class LiveConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get('user')
        if user is None or not user.is_authenticated:
            await self.close()
            return
        self.group = live.user_group(user.pk)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if hasattr(self, 'group'):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if content.get('action') == 'read':
            await database_sync_to_async(live.mark_read)(self.scope['user'], content.get('chat'))

    async def live_event(self, event):
        await self.send_json(event['payload'])
