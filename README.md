# Делово

Сайт поиска работы и сотрудников во всех сферах деятельности.

Стек: Python 3.14, Django 6.1, Bootstrap 5.3.8, SQLite.

## Первый запуск (Windows)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations accounts jobs
python manage.py migrate
python manage.py loaddata categories
python manage.py createsuperuser
python manage.py test
python manage.py runserver
```

Сайт: http://127.0.0.1:8000/, управление: http://127.0.0.1:8000/admin/

Чтобы посмотреть сайт с наполнением, создайте вакансии от вымышленных организаций по всем сферам
(повторный запуск добавляет ещё, удалить все: `python manage.py seed_vacancies --clear`):

```bash
python manage.py seed_vacancies --count 100
```

## Почта при разработке (Mailpit)

Письма (восстановление пароля, уведомления об откликах) в режиме разработки отправляются
в [Mailpit](https://mailpit.axllent.org/) — локальный почтовый ящик для проверки писем.
Запустите `mailpit.exe` и откройте http://127.0.0.1:8025 — там появятся все письма сайта.
Сайт и Mailpit можно запустить одной командой (Mailpit откроется в отдельном окне;
путь к нему по умолчанию — `Рабочий стол\mailpit\mailpit.exe`, другой можно задать в `MAILPIT_EXE`):

```bash
powershell -ExecutionPolicy Bypass -File .\start_dev.ps1
```
Если Mailpit не запущен, письма не отправятся: ошибка будет только в окне `runserver`,
а сайт продолжит работать (уведомления сохранятся на сайте).

## Как устроена работа

1. Пользователь регистрируется как соискатель или как организация (с названием и ИНН)
   и даёт согласие на обработку персональных данных.
2. Организация размещает вакансию, она попадает на проверку. Соискатели размещать вакансии не могут.
3. Модератор в разделе управления публикует или отклоняет вакансию (действия над списком).
4. Соискатель находит вакансию через поиск и откликается.
5. Работодатель видит отклики в разделе «Мои вакансии» и меняет их статус,
   соискатель видит ответ в разделе «Мои отклики».

## Перед публикацией в интернете

- задайте переменные окружения `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`,
  `DJANGO_ALLOWED_HOSTS`, а при работе по HTTPS — `DJANGO_HTTPS=1`;
- настройте почту для писем восстановления пароля и уведомлений: `DJANGO_EMAIL_HOST` (например, `smtp.yandex.ru`),
  `DJANGO_EMAIL_PORT` (465 или 587), `DJANGO_EMAIL_USER`, `DJANGO_EMAIL_PASSWORD`, при необходимости
  `DJANGO_EMAIL_FROM`. Пока они не заданы, в режиме разработки письма уходят в Mailpit (см. ниже);
- заполните страницу «Политика обработки персональных данных» (`templates/jobs/privacy.html`);
- соберите статику: `python manage.py collectstatic`.
