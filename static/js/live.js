// Живые обновления по вебсокету /ws/live/ (jobs/consumers.py, jobs/live.py): новые сообщения,
// счётчик непрочитанных у «Сообщений» и всплывающие подсказки. Страница переписки (chat.js) слушает
// события «live:message» и «live:read» и сама показывает сообщение. Без вебсокета сайт работает как раньше.
(function () {
  'use strict';

  const toasts = document.querySelector('[data-live-toasts]');
  const queue = [];
  let socket = null;
  let retry = 1000;

  function connect() {
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
    socket = new WebSocket(`${scheme}://${location.host}/ws/live/`);
    socket.addEventListener('open', () => {
      retry = 1000;
      while (queue.length) socket.send(queue.shift());
    });
    socket.addEventListener('message', (event) => {
      let data;
      try { data = JSON.parse(event.data); } catch (error) { return; }
      handle(data);
    });
    // Обрыв (сон ноутбука, перезапуск сервера) — переподключаемся всё реже, до раза в 30 секунд.
    socket.addEventListener('close', () => {
      setTimeout(connect, retry);
      retry = Math.min(retry * 2, 30000);
    });
  }

  function send(data) {
    const text = JSON.stringify(data);
    if (socket && socket.readyState === WebSocket.OPEN) socket.send(text);
    else queue.push(text);
  }

  function setUnread(count) {
    document.querySelectorAll('[data-unread-messages]').forEach((badge) => {
      badge.textContent = String(count);
      badge.setAttribute('aria-label', `непрочитанных: ${count}`);
      badge.hidden = !count;
    });
  }

  function showToast(data) {
    if (!toasts || !window.bootstrap) return;
    const toast = document.createElement('div');
    toast.className = 'toast live-toast';
    toast.innerHTML =
      '<div class="toast-body d-flex align-items-start gap-2">' +
      '<div class="flex-grow-1"><strong>Новое сообщение</strong> от <span data-from></span>' +
      '<div class="small live-toast-vacancy" data-vacancy></div>' +
      '<a class="small" data-link>Открыть переписку</a></div>' +
      '<button type="button" class="btn-close" data-bs-dismiss="toast" aria-label="Закрыть подсказку"></button>' +
      '</div>';
    // Текст — только через textContent: имена и названия приходят от пользователей.
    toast.querySelector('[data-from]').textContent = data.from;
    toast.querySelector('[data-vacancy]').textContent = `по вакансии «${data.vacancy}»`;
    toast.querySelector('[data-link]').href = data.chat;
    toasts.append(toast);
    toast.addEventListener('hidden.bs.toast', () => toast.remove());
    new window.bootstrap.Toast(toast, { delay: 8000 }).show();
  }

  function handle(data) {
    if (data.type === 'unread') {
      setUnread(data.unread);
    } else if (data.type === 'read') {
      document.dispatchEvent(new CustomEvent('live:read', { detail: data }));
    } else if (data.type === 'message') {
      // Если открыта эта переписка, chat.js покажет сообщение и отменит событие — подсказка не нужна.
      const shownInChat = !document.dispatchEvent(new CustomEvent('live:message', { detail: data, cancelable: true }));
      if (!data.mine && !shownInChat) {
        setUnread(data.unread);
        showToast(data);
      }
    }
  }

  window.dlLive = { send };
  if ('WebSocket' in window) connect();
})();
