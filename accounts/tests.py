from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from django.core.exceptions import ValidationError

from .models import PersonalDataConsent, Profile, is_organization, validate_inn


class AccountsTestCase(TestCase):
    def registration_data(self, **overrides):
        data = {
            'account_type': 'seeker',
            'username': 'ivanov', 'email': 'ivanov@example.com',
            'first_name': 'Иван', 'last_name': 'Иванов',
            'password1': 'Надёжный-пароль-2026', 'password2': 'Надёжный-пароль-2026',
            'personal_data_consent': 'on',
        }
        data.update(overrides)
        return data

    def test_register_requires_consent(self):
        data = self.registration_data()
        data.pop('personal_data_consent')
        self.client.post(reverse('accounts:register'), data)
        self.assertFalse(User.objects.filter(username='ivanov').exists())

    def test_register_logs_in_and_saves_consent(self):
        response = self.client.post(reverse('accounts:register'), self.registration_data())
        self.assertRedirects(response, reverse('jobs:home'))
        user = User.objects.get(username='ivanov')
        self.assertTrue(PersonalDataConsent.objects.filter(user=user).exists())
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_registration_sends_welcome_notifications(self):
        from django.core import mail

        from jobs.models import Notification

        self.client.post(reverse('accounts:register'), self.registration_data())
        user = User.objects.get(username='ivanov')
        texts = list(Notification.objects.filter(user=user).values_list('text', flat=True))
        self.assertEqual(len(texts), 3)
        self.assertTrue(texts[0].startswith('Вы зарегистрировались на сайте «Делово». Добро пожаловать!'))
        self.assertIn('резюме', texts[1].lower() + texts[2].lower())
        self.assertEqual(len(mail.outbox), 1)  # одно приветственное письмо, уведомления — только на сайте
        letter = mail.outbox[0]
        self.assertEqual(letter.to, ['ivanov@example.com'])
        self.assertEqual(letter.subject, 'Добро пожаловать на «Делово»!')
        self.assertIn('Здравствуйте, Иван!', letter.body)
        self.assertIn('Имя пользователя для входа: ivanov', letter.body)
        self.assertIn('http://testserver/my/resume/', letter.body)
        response = self.client.get(reverse('jobs:home'))
        self.assertContains(response, 'непрочитанных: 3')

        self.client.logout()
        self.client.post(reverse('accounts:register'), self.registration_data(
            username='romashka', email='hr@romashka.ru', account_type='organization',
            organization_name='ООО «Ромашка»', inn='1234567894',
        ))
        org = User.objects.get(username='romashka')
        first = Notification.objects.filter(user=org).first()
        self.assertIn('Организация «ООО «Ромашка»» зарегистрирована', first.text)
        self.assertTrue(Notification.objects.filter(user=org, url=reverse('jobs:vacancy_create')).exists())
        self.assertIn('Здравствуйте, ООО «Ромашка»!', mail.outbox[-1].body)
        self.assertIn('http://testserver/vacancies/new/', mail.outbox[-1].body)

    def test_registration_survives_mail_failure(self):
        from unittest import mock

        with mock.patch('jobs.notifications.send_mail', side_effect=ConnectionRefusedError):
            response = self.client.post(reverse('accounts:register'), self.registration_data())
        self.assertRedirects(response, reverse('jobs:home'))
        self.assertTrue(User.objects.filter(username='ivanov').exists())

    def test_register_seeker_by_default(self):
        self.client.post(reverse('accounts:register'), self.registration_data(account_type='seeker'))
        user = User.objects.get(username='ivanov')
        self.assertEqual(user.profile.account_type, Profile.AccountType.SEEKER)
        self.assertFalse(is_organization(user))

    def test_register_organization_requires_name_and_valid_inn(self):
        url = reverse('accounts:register')
        response = self.client.post(url, self.registration_data(account_type='organization'))
        self.assertContains(response, 'Укажите название организации.')
        self.assertContains(response, 'Укажите ИНН организации.')
        response = self.client.post(url, self.registration_data(
            account_type='organization', organization_name='ООО «Ромашка»', inn='1234567890',
        ))
        self.assertContains(response, 'контрольные цифры не совпадают')
        self.assertFalse(User.objects.filter(username='ivanov').exists())

        self.client.post(url, self.registration_data(
            account_type='organization', organization_name='ООО «Ромашка»', inn='1234 567 894',
        ))
        user = User.objects.get(username='ivanov')
        self.assertTrue(is_organization(user))
        self.assertEqual(user.profile.inn, '1234567894')
        self.assertEqual(user.profile.organization_name, 'ООО «Ромашка»')

    def test_validate_inn(self):
        for inn in ('1234567894', '500100732259'):
            validate_inn(inn)
        for inn in ('1234567890', '12345', 'abcdefghij', '500100732250'):
            with self.assertRaises(ValidationError, msg=inn):
                validate_inn(inn)

    def test_user_without_profile_is_seeker(self):
        self.assertFalse(is_organization(User.objects.create_user('old', 'old@example.com', 'x')))

    def test_organization_edits_its_data_in_profile(self):
        user = User.objects.create_user('org', 'org@example.com', 'x')
        Profile.objects.create(user=user, account_type='organization', organization_name='ООО «А»', inn='1234567894')
        self.client.force_login(user)
        self.client.post(reverse('accounts:profile'), {
            'organization_name': 'ООО «Б»', 'inn': '1234567894',
            'first_name': 'Анна', 'last_name': '', 'email': 'org@example.com',
        })
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.organization_name, 'ООО «Б»')

    def test_email_must_be_unique(self):
        User.objects.create_user('other', 'ivanov@example.com', 'x')
        self.client.post(reverse('accounts:register'), self.registration_data(email='IVANOV@example.com'))
        self.assertFalse(User.objects.filter(username='ivanov').exists())

    def test_login_page_links_to_password_reset(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertContains(response, 'Забыли пароль?')
        self.assertContains(response, reverse('accounts:password_reset'))

    def test_password_reset_full_flow(self):
        import re

        from django.core import mail

        user = User.objects.create_user('petrov', 'petrov@example.com', 'старый-пароль-2026', first_name='Пётр')
        response = self.client.post(reverse('accounts:password_reset'), {'email': 'PETROV@example.com'})
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        letter = mail.outbox[0]
        self.assertEqual(letter.to, ['petrov@example.com'])
        self.assertIn('Делово', letter.subject)
        self.assertIn('Здравствуйте, Пётр!', letter.body)

        link = re.search(r'http://testserver(/accounts/password/reset/\S+/)', letter.body).group(1)
        response = self.client.get(link, follow=True)
        self.assertContains(response, 'Придумайте новый пароль')
        new_password = 'Новый-надёжный-пароль-2026'
        response = self.client.post(response.redirect_chain[-1][0], {
            'new_password1': new_password, 'new_password2': new_password,
        })
        self.assertRedirects(response, reverse('accounts:password_reset_complete'))
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))

        # Повторно ссылкой воспользоваться нельзя.
        self.assertContains(self.client.get(link, follow=True), 'Ссылка недействительна')

    def test_password_reset_mail_server_down_does_not_crash(self):
        from unittest import mock

        User.objects.create_user('petrov', 'petrov@example.com', 'x')
        with mock.patch('django.core.mail.EmailMultiAlternatives.send', side_effect=ConnectionRefusedError):
            response = self.client.post(reverse('accounts:password_reset'), {'email': 'petrov@example.com'})
        self.assertRedirects(response, reverse('accounts:password_reset_done'))

    def test_password_reset_unknown_email_reveals_nothing(self):
        from django.core import mail

        response = self.client.post(reverse('accounts:password_reset'), {'email': 'nobody@example.com'})
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

    def test_password_reset_when_logged_in_goes_only_to_own_email(self):
        from django.core import mail

        user = User.objects.create_user('petrov', 'petrov@example.com', 'x')
        User.objects.create_user('other', 'other@example.com', 'x')
        self.client.force_login(user)
        response = self.client.get(reverse('accounts:password_reset'))
        self.assertContains(response, 'petrov@example.com')
        self.assertNotContains(response, 'name="email"')
        # Чужая почта в запросе игнорируется.
        response = self.client.post(reverse('accounts:password_reset'), {'email': 'other@example.com'})
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual([letter.to for letter in mail.outbox], [['petrov@example.com']])

    def test_password_reset_when_logged_in_without_email(self):
        from django.core import mail

        user = User.objects.create_user('noemail', '', 'x')
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse('accounts:password_reset')), 'Добавьте почту в профиле')
        response = self.client.post(reverse('accounts:password_reset'), {'email': 'other@example.com'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_stale_form_shows_russian_csrf_page(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.get(reverse('accounts:login'))
        response = client.post(
            reverse('accounts:login'), {'username': 'x', 'password': 'y', 'csrfmiddlewaretoken': 'устаревший'},
            headers={'Referer': 'http://testserver/accounts/login/'},
        )
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Страница устарела', status_code=403)
        self.assertContains(response, 'href="http://testserver/accounts/login/"', status_code=403)
        self.assertNotContains(response, 'CSRF token', status_code=403)

        response = client.post(reverse('accounts:login'), {}, headers={'Referer': 'https://evil.example.com/'})
        self.assertContains(response, f'href="{reverse("jobs:home")}">Вернуться', status_code=403)

    def test_password_change_checks_current_password_first(self):
        from django.core import mail

        user = User.objects.create_user('petrov', 'petrov@example.com', 'Старый-пароль-2026')
        self.client.force_login(user)
        new_url = reverse('accounts:password_change_new')
        self.assertRedirects(self.client.get(new_url), reverse('accounts:password_change'))

        response = self.client.post(reverse('accounts:password_change'), {'current_password': 'Старый-пароль-2026'})
        self.assertRedirects(response, new_url)
        self.assertContains(self.client.get(new_url), 'Шаг 2 из 2')
        self.assertEqual(len(mail.outbox), 0)

        new_password = 'Новый-надёжный-пароль-2026'
        response = self.client.post(new_url, {'new_password1': new_password, 'new_password2': new_password})
        self.assertRedirects(response, reverse('accounts:profile'))
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))
        self.assertIn('_auth_user_id', self.client.session)  # не разлогинило
        self.assertIn('Пароль от вашей учётной записи изменён', mail.outbox[-1].subject)
        # Подтверждение одноразовое.
        self.assertRedirects(self.client.get(new_url), reverse('accounts:password_change'))

    def test_wrong_password_warns_by_email_and_locks(self):
        from django.core import mail
        from django.core.cache import cache

        from jobs.models import Notification

        cache.clear()
        user = User.objects.create_user('petrov', 'petrov@example.com', 'Старый-пароль-2026')
        self.client.force_login(user)
        url = reverse('accounts:password_change')
        response = self.client.post(url, {'current_password': 'не-тот'}, REMOTE_ADDR='10.0.0.7')
        self.assertContains(response, 'Пароль неверный.')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Подозрительная активность', mail.outbox[0].subject)
        self.assertIn('IP 10.0.0.7', mail.outbox[0].body)
        self.assertTrue(Notification.objects.filter(user=user, text__startswith='Подозрительная активность').exists())

        for _ in range(4):
            self.client.post(url, {'current_password': 'не-тот'})
        self.assertEqual(len(mail.outbox), 1)  # не чаще раза в 15 минут
        response = self.client.post(url, {'current_password': 'Старый-пароль-2026'})
        self.assertContains(response, 'Слишком много неверных попыток')
        self.assertNotIn('password_verified_at', self.client.session)
        cache.clear()

    def test_account_delete_with_email_code(self):
        import re

        from django.core import mail

        user = User.objects.create_user('petrov', 'petrov@example.com', 'x')
        Profile.objects.create(user=user)
        self.client.force_login(user)
        url = reverse('accounts:account_delete')
        self.assertContains(self.client.get(url), 'Отправить код на почту')

        # Без кода удалить нельзя.
        self.client.post(url, {'action': 'delete', 'code': '000000', 'agree': 'on'})
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

        self.client.post(url, {'action': 'send_code'})
        code = re.search(r'Код подтверждения: (\d{6})', mail.outbox[-1].body).group(1)
        self.assertNotIn(code, str(dict(self.client.session)))  # в сессии только хеш

        wrong = '1' * 6 if code != '1' * 6 else '2' * 6
        response = self.client.post(url, {'action': 'delete', 'code': wrong, 'agree': 'on'})
        self.assertContains(response, 'Осталось попыток: 4')
        response = self.client.post(url, {'action': 'delete', 'code': code})
        self.assertContains(response, 'Подтвердите, что понимаете последствия удаления.')
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

        response = self.client.post(url, {'action': 'delete', 'code': code, 'agree': 'on'})
        self.assertRedirects(response, reverse('jobs:home'))
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertFalse(Profile.objects.filter(user_id=user.pk).exists())
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn('учётная запись удалена', mail.outbox[-1].subject)

    def test_delete_code_burns_after_attempts_and_staff_cannot_delete(self):
        from django.core import mail

        user = User.objects.create_user('petrov', 'petrov@example.com', 'x')
        self.client.force_login(user)
        url = reverse('accounts:account_delete')
        self.client.post(url, {'action': 'send_code'})
        for _ in range(5):
            response = self.client.post(url, {'action': 'delete', 'code': 'abcdef', 'agree': 'on'})
        self.assertContains(response, 'Попытки закончились')
        self.assertNotIn('delete_code_hash', self.client.session)
        self.assertEqual(len(mail.outbox), 1)

        admin = User.objects.create_user('boss', 'boss@example.com', 'x', is_staff=True)
        self.client.force_login(admin)
        self.assertRedirects(self.client.get(url), reverse('accounts:profile'))

    def test_account_without_email_deleted_by_password(self):
        user = User.objects.create_user('old', '', 'Старый-пароль-2026')
        self.client.force_login(user)
        url = reverse('accounts:account_delete')
        self.assertContains(self.client.get(url), 'вместо кода введите текущий пароль')
        response = self.client.post(url, {'action': 'delete', 'password': 'не-тот', 'agree': 'on'})
        self.assertContains(response, 'Пароль неверный.')
        self.client.post(url, {'action': 'delete', 'password': 'Старый-пароль-2026', 'agree': 'on'})
        self.assertFalse(User.objects.filter(pk=user.pk).exists())

    def test_profile_has_password_block(self):
        user = User.objects.create_user('petrov', 'petrov@example.com', 'x')
        self.client.force_login(user)
        response = self.client.get(reverse('accounts:profile'))
        self.assertContains(response, '<h2 class="h5 mb-1">Пароль</h2>', html=False)
        self.assertContains(response, reverse('accounts:password_change'))

    def test_logout_by_post(self):
        user = User.objects.create_user('petrov', 'p@example.com', 'x')
        self.client.force_login(user)
        response = self.client.post(reverse('accounts:logout'))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)
