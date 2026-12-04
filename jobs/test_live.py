from unittest import mock

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser, User
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from accounts.models import Profile

from . import live
from .consumers import LiveConsumer
from .models import Application, Category, Message, Notification, Vacancy

PASSWORD = 'Надёжный-пароль-2026'


def make_chat():
    org = User.objects.create_user('org', 'org@example.com', PASSWORD)
    Profile.objects.create(user=org, account_type=Profile.AccountType.ORGANIZATION,
                           organization_name='ООО «Склад»', inn='1234567894')
    seeker = User.objects.create_user('seeker', 'seeker@example.com', PASSWORD, first_name='Иван', last_name='Петров')
    vacancy = Vacancy.objects.create(
        owner=org, category=Category.objects.create(title='Склад и логистика'), title='Кладовщик',
        company_name='ООО «Склад»', city='Самара', description='Приёмка товара.', status=Vacancy.Status.PUBLISHED,
    )
    application = Application.objects.create(vacancy=vacancy, applicant=seeker, phone='+7 999 888 77 66')
    return org, seeker, application


class ChatLiveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.seeker, cls.application = make_chat()
        cls.url = cls.application.get_chat_url()

    def test_message_is_sent_live_to_both_sides(self):
        self.client.force_login(self.seeker)
        with mock.patch.object(live, 'send') as send:
            response = self.client.post(self.url, {'text': 'Здравствуйте!'}, headers={'Accept': 'application/json'})
        self.assertEqual(response.status_code, 200)
        message = Message.objects.get()
        self.assertEqual(response.json()['id'], f'm{message.pk}')
        self.assertIn('Здравствуйте!', response.json()['html'])
        self.assertIn('is-mine', response.json()['html'])

        payloads = {user.username: payload for (user, payload), _ in send.call_args_list}
        to_org = payloads['org']
        self.assertEqual((to_org['type'], to_org['chat'], to_org['mine'], to_org['unread']), ('message', self.url, False, 1))
        self.assertEqual(to_org['from'], 'Иван Петров')
        self.assertIn('is-theirs', to_org['html'])
        self.assertTrue(payloads['seeker']['mine'])

    def test_without_javascript_form_still_redirects(self):
        self.client.force_login(self.seeker)
        response = self.client.post(self.url, {'text': 'Здравствуйте!'})
        self.assertRedirects(response, f'{self.url}#m{Message.objects.get().pk}')

    def test_empty_message_returns_error(self):
        self.client.force_login(self.seeker)
        response = self.client.post(self.url, {'text': '   '}, headers={'Accept': 'application/json'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['errors'], ['Обязательное поле.'])
        self.assertFalse(Message.objects.exists())

    def test_opening_chat_updates_counter_and_read_mark(self):
        Message.objects.create(application=self.application, author=self.seeker, text='Вопрос')
        self.client.force_login(self.org)
        with mock.patch.object(live, 'send') as send:
            self.client.get(self.url)
        sent = [(user.username, payload) for (user, payload), _ in send.call_args_list]
        self.assertIn(('org', {'type': 'unread', 'unread': 0}), sent)
        self.assertIn(('seeker', {'type': 'read', 'chat': self.url}), sent)

    def test_mark_read_only_for_participants(self):
        Message.objects.create(application=self.application, author=self.seeker, text='Вопрос')
        stranger = User.objects.create_user('stranger', 'stranger@example.com', PASSWORD)
        with mock.patch.object(live, 'send'):
            live.mark_read(stranger, self.url)
            self.assertFalse(Message.objects.get().is_read)
            live.mark_read(self.org, '/vacancies/')  # не адрес переписки
            live.mark_read(self.org, self.url)
        self.assertTrue(Message.objects.get().is_read)

    def test_counter_badge_is_always_in_menu(self):
        self.client.force_login(self.org)
        response = self.client.get(reverse('jobs:home'))
        self.assertContains(response, 'data-unread-messages')
        self.assertContains(response, 'js/live.js')
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('jobs:home')), 'js/live.js')


class MessageNotificationTests(TestCase):
    """Одно уведомление на переписку, а не строка на каждое сообщение."""

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.seeker, cls.application = make_chat()
        cls.url = cls.application.get_chat_url()

    def send(self, text):
        self.client.force_login(self.seeker)
        self.client.post(self.url, {'text': text})

    def org_notifications(self):
        return list(Notification.objects.filter(user=self.org, url=self.url))

    def test_several_messages_make_one_notification_and_one_letter(self):
        from django.core import mail

        for text in ('Здравствуйте!', 'Есть вопрос', 'По графику'):
            self.send(text)
        notifications = self.org_notifications()
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0].text, '3 новых сообщения по вакансии «Кладовщик» от Иван Петров')
        self.assertFalse(notifications[0].is_read)
        self.assertEqual([letter.to for letter in mail.outbox], [['org@example.com']])

    def test_after_reading_next_message_reuses_notification(self):
        from django.core import mail

        self.send('Здравствуйте!')
        self.client.force_login(self.org)
        self.client.get(self.url)  # открыл переписку — уведомление прочитано
        self.assertTrue(self.org_notifications()[0].is_read)

        self.send('Ещё вопрос')
        notifications = self.org_notifications()
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0].text, 'Новое сообщение по вакансии «Кладовщик» от Иван Петров')
        self.assertFalse(notifications[0].is_read)
        self.assertEqual(len(mail.outbox), 2)  # новое письмо — после того как прошлое увидели

    def test_message_text_plurals(self):
        from .notifications import message_text

        self.assertEqual(message_text(1, 'Кладовщик', 'Иван'), 'Новое сообщение по вакансии «Кладовщик» от Иван')
        self.assertTrue(message_text(2, 'К', 'И').startswith('2 новых сообщения'))
        self.assertTrue(message_text(5, 'К', 'И').startswith('5 новых сообщений'))
        self.assertTrue(message_text(21, 'К', 'И').startswith('21 новое сообщение'))


class LiveConsumerTests(TransactionTestCase):
    async def connect(self, user):
        communicator = WebsocketCommunicator(LiveConsumer.as_asgi(), '/ws/live/')
        communicator.scope['user'] = user
        connected, _ = await communicator.connect()
        return communicator, connected

    async def test_guest_is_rejected(self):
        communicator, connected = await self.connect(AnonymousUser())
        self.assertFalse(connected)

    async def test_user_receives_own_events_and_can_mark_read(self):
        org, seeker, application = await sync_to_async(make_chat)()
        await database_sync_to_async(Message.objects.create)(application=application, author=seeker, text='Вопрос')
        communicator, connected = await self.connect(org)
        self.assertTrue(connected)

        await get_channel_layer().group_send(live.user_group(org.pk), {'type': 'live.event', 'payload': {'type': 'unread', 'unread': 3}})
        self.assertEqual(await communicator.receive_json_from(), {'type': 'unread', 'unread': 3})

        chat_url = await sync_to_async(application.get_chat_url)()
        await communicator.send_json_to({'action': 'read', 'chat': chat_url})
        self.assertEqual(await communicator.receive_json_from(), {'type': 'unread', 'unread': 0})
        message = await database_sync_to_async(Message.objects.get)()
        self.assertTrue(message.is_read)
        await communicator.disconnect()
