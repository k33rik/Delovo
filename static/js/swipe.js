// Карточки подбора работы «как в Тиндере»: по одной вакансии за раз.
// Влево — пропустить, вправо — в избранное, «Откликнуться» открывает отклик в новой вкладке.
// Без JavaScript карточки показываются обычным списком.
(function () {
  const root = document.querySelector('[data-swipe]');
  if (!root) return;

  const deck = root.querySelector('[data-deck]');
  const cards = Array.from(deck.querySelectorAll('[data-card]'));
  const status = root.querySelector('[data-swipe-status]');
  const counter = root.querySelector('[data-swipe-current]');
  const modalElement = document.getElementById('swipe-done');
  const csrfToken = root.querySelector('[name=csrfmiddlewaretoken]').value;
  const THRESHOLD = 110;
  const stats = { favorite: 0, apply: 0, skip: 0 };
  let index = 0;
  let busy = false;

  root.classList.add('is-active');
  status.hidden = false;

  function layout() {
    cards.forEach((card, i) => {
      const depth = i - index;
      card.hidden = depth < 0 || depth > 2;
      card.dataset.depth = depth;
      card.inert = depth !== 0;
      card.style.zIndex = String(cards.length - i);
    });
    counter.textContent = String(index + 1);
  }

  function finish() {
    status.hidden = true;
    deck.hidden = true;
    Object.entries(stats).forEach(([kind, value]) => {
      modalElement.querySelector(`[data-stat="${kind}"]`).textContent = String(value);
    });
    modalElement.querySelector('[data-favorites-hint]').hidden = stats.favorite === 0;
    window.bootstrap.Modal.getOrCreateInstance(modalElement).show();
  }

  const FLY = {
    left: 'translate(-140%, 2rem) rotate(-18deg)',
    right: 'translate(140%, 2rem) rotate(18deg)',
    up: 'translate(0, -130%)',
  };

  function next(kind, direction) {
    if (busy || index >= cards.length) return;
    busy = true;
    stats[kind] += 1;
    const card = cards[index];
    // Если фокус был в уходящей карточке (работа с клавиатуры или диктором) — перенесём его дальше.
    const hadFocus = card.contains(document.activeElement);
    card.classList.remove('is-dragging');
    card.style.transform = FLY[direction];
    card.style.opacity = '0';
    window.setTimeout(() => {
      card.hidden = true;
      index += 1;
      busy = false;
      if (index >= cards.length) {
        finish();
      } else {
        layout();
        if (hadFocus) cards[index].focus();
      }
    }, 300);
  }

  function addToFavorites(card) {
    const button = card.querySelector('[data-action="favorite"]');
    button.classList.add('is-active');
    button.textContent = '♥ В избранном';
    fetch(card.dataset.favoriteUrl, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrfToken, Accept: 'application/json' },
      body: new URLSearchParams({ action: 'add' }),
      credentials: 'same-origin',
    }).then((response) => {
      if (!response.ok) throw new Error(response.status);
    }).catch(() => {
      window.alert(`Не удалось добавить вакансию в избранное. Попробуйте ещё раз со страницы вакансии.`);
    });
  }

  // Действие над верхней карточкой.
  function act(action, card) {
    if (action === 'skip') {
      next('skip', 'left');
    } else if (action === 'favorite') {
      addToFavorites(card);
      next('favorite', 'right');
    } else if (action === 'apply') {
      next('apply', 'up');
    }
  }

  root.addEventListener('click', (event) => {
    const control = event.target.closest('[data-action]');
    if (!control) return;
    const card = control.closest('[data-card]');
    if (card !== cards[index]) return;
    // Ссылка «Откликнуться» сама откроет новую вкладку.
    if (control.tagName === 'BUTTON') event.preventDefault();
    act(control.dataset.action, card);
  });

  // Перетаскивание мышью или пальцем.
  let drag = null;
  root.addEventListener('pointerdown', (event) => {
    const card = event.target.closest('[data-card]');
    if (busy || card !== cards[index] || event.target.closest('a, button')) return;
    drag = { card, x: event.clientX, y: event.clientY, dx: 0 };
    card.classList.add('is-dragging');
    card.setPointerCapture(event.pointerId);
  });
  root.addEventListener('pointermove', (event) => {
    if (!drag) return;
    drag.dx = event.clientX - drag.x;
    const dy = (event.clientY - drag.y) / 4;
    drag.card.style.transform = `translate(${drag.dx}px, ${dy}px) rotate(${drag.dx / 18}deg)`;
    drag.card.style.setProperty('--like', String(Math.max(0, Math.min(1, drag.dx / THRESHOLD))));
    drag.card.style.setProperty('--skip', String(Math.max(0, Math.min(1, -drag.dx / THRESHOLD))));
  });
  function release() {
    if (!drag) return;
    const { card, dx } = drag;
    drag = null;
    card.style.setProperty('--like', '0');
    card.style.setProperty('--skip', '0');
    if (dx > THRESHOLD || dx < -THRESHOLD) {
      act(dx > 0 ? 'favorite' : 'skip', card);
      return;
    }
    card.classList.remove('is-dragging');
    card.style.transform = '';
  }
  root.addEventListener('pointerup', release);
  root.addEventListener('pointercancel', release);

  // Стрелки на клавиатуре, пока окно в конце не открыто и курсор не в поле ввода.
  document.addEventListener('keydown', (event) => {
    if (index >= cards.length || event.target.closest('input, textarea, select')) return;
    if (event.key === 'ArrowLeft') act('skip', cards[index]);
    if (event.key === 'ArrowRight') act('favorite', cards[index]);
  });

  // Окно закрыли кликом вне него или Esc — вернём фокус к заголовку результатов, а не в никуда.
  modalElement.addEventListener('hidden.bs.modal', () => {
    const editor = document.getElementById('quiz-edit');
    if (editor && !editor.hidden && editor.contains(document.activeElement)) return;
    const heading = root.closest('section').querySelector('.section-title');
    if (heading && !document.activeElement.closest('#quiz-edit')) {
      heading.setAttribute('tabindex', '-1');
      heading.focus();
    }
  });

  // «Изменить ответы»: закрыть окно и показать опросник с текущими ответами.
  modalElement.querySelector('[data-edit-answers]').addEventListener('click', () => {
    const editor = document.getElementById('quiz-edit');
    window.bootstrap.Modal.getInstance(modalElement).hide();
    editor.hidden = false;
    editor.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  layout();
})();
