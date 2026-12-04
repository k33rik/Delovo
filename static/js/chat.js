// Страница переписки: сообщения отправляются без перезагрузки, новые приходят по вебсокету (live.js),
// «прочитано» у своих сообщений появляется, как только собеседник их увидел. Без JS форма отправляется обычно.
(function () {
  'use strict';

  const chat = document.querySelector('[data-chat]');
  const form = document.getElementById('chat-form');
  if (!chat || !form || !window.fetch) return;

  const url = chat.dataset.chat;
  const textarea = form.querySelector('textarea');
  const button = form.querySelector('[type="submit"]');
  const hint = form.querySelector('[data-chat-error]');
  // На телефоне Enter на экранной клавиатуре — перенос строки, отправка — кнопкой.
  const enterSends = !window.matchMedia('(pointer: coarse)').matches;
  const hintText = hint
    ? hint.textContent.trim() + (enterSends ? ' Enter — отправить, Shift+Enter — новая строка.' : '')
    : '';
  if (hint) hint.textContent = hintText;
  let pendingRead = false;

  function append(id, html) {
    // Своё сообщение приходит дважды — ответом на отправку и по вебсокету; показываем один раз.
    if (document.getElementById(id)) return;
    const empty = chat.querySelector('[data-chat-empty]');
    if (empty) empty.remove();
    chat.insertAdjacentHTML('beforeend', html);
    chat.lastElementChild.scrollIntoView({ block: 'nearest' });
  }

  function markRead() {
    if (window.dlLive) window.dlLive.send({ action: 'read', chat: url });
  }

  function setHint(text, isError) {
    if (!hint) return;
    hint.textContent = text;
    hint.classList.toggle('chat-error', isError);
  }

  document.addEventListener('live:message', (event) => {
    if (event.detail.chat !== url) return;
    event.preventDefault();
    append(event.detail.id, event.detail.html);
    if (event.detail.mine) return;
    // Вкладка в фоне — отметим прочитанным, когда человек к ней вернётся.
    if (document.visibilityState === 'visible') markRead();
    else pendingRead = true;
  });

  document.addEventListener('visibilitychange', () => {
    if (pendingRead && document.visibilityState === 'visible') {
      pendingRead = false;
      markRead();
    }
  });

  document.addEventListener('live:read', (event) => {
    if (event.detail.chat !== url) return;
    chat.querySelectorAll('.chat-read[hidden]').forEach((mark) => { mark.hidden = false; });
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    button.disabled = true;
    try {
      const response = await fetch(form.action, {
        method: 'POST', body: new FormData(form), headers: { Accept: 'application/json' }, credentials: 'same-origin',
      });
      const data = await response.json();
      if (response.ok) {
        append(data.id, data.html);
        form.reset();
        setHint(hintText, false);
        textarea.focus();
      } else {
        setHint((data.errors || []).join(' ') || 'Не удалось отправить сообщение. Попробуйте ещё раз.', true);
        textarea.focus();
      }
    } catch (error) {
      form.submit();  // нет связи со скриптом — отправляем обычной формой
    } finally {
      button.disabled = false;
    }
  });

  // Enter (и Ctrl/Cmd+Enter) отправляет сообщение, Shift+Enter — новая строка.
  // Пока идёт набор через IME (isComposing), Enter подтверждает ввод и ничего не отправляет.
  textarea.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || event.isComposing || event.shiftKey) return;
    if (!enterSends && !event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    if (textarea.value.trim() && !button.disabled) form.requestSubmit();
  });
})();
