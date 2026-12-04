// Окно «Ваш город» (templates/_city_modal.html): раскрывающийся список городов с поиском по началу названия.
// «ул» → Ульяновск, Улан-Удэ; регистр и «ё» не важны. Стрелки — выбор, Enter — подставить, Esc — свернуть список.
// Города и число вакансий в них — JSON из jobs/cities.py. Без JS остаётся обычное текстовое поле.
(function () {
  const modal = document.getElementById('city-modal');
  const input = document.getElementById('city-input');
  const listbox = document.getElementById('city-listbox');
  const data = document.getElementById('city-options-data');
  if (!modal || !input || !listbox || !data) return;

  const cities = JSON.parse(data.textContent);
  const key = (text) => text.toLowerCase().replace(/ё/g, 'е').trim();
  let shown = [];
  let active = -1;

  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-controls', listbox.id);
  input.setAttribute('aria-expanded', 'false');

  function plural(n) {
    const mod10 = n % 10;
    const mod100 = n % 100;
    if (mod10 === 1 && mod100 !== 11) return 'вакансия';
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 'вакансии';
    return 'вакансий';
  }

  function option(city, index, query) {
    const item = document.createElement('li');
    item.id = 'city-option-' + index;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', 'false');
    item.dataset.index = index;
    const name = document.createElement('span');
    if (query) {
      const match = document.createElement('strong');
      match.textContent = city.name.slice(0, query.length);
      name.append(match, city.name.slice(query.length));
    } else {
      name.textContent = city.name;
    }
    item.append(name);
    if (city.count) {
      const count = document.createElement('span');
      count.className = 'city-option-count';
      count.textContent = city.count + ' ' + plural(city.count);
      item.append(count);
    }
    return item;
  }

  // Список по введённому началу. Если в поле уже целиком выбранный город — показываем все, чтобы выбрать другой.
  function render(showAllForExact) {
    let query = key(input.value);
    if (showAllForExact && cities.some((city) => key(city.name) === query)) query = '';
    shown = cities.filter((city) => key(city.name).startsWith(query));
    listbox.replaceChildren(...shown.map((city, index) => option(city, index, query)));
    if (!shown.length) {
      const empty = document.createElement('li');
      empty.className = 'city-empty';
      empty.textContent = 'Такого города нет в списке — сохраним, как написано.';
      listbox.append(empty);
    }
    setActive(-1);
    listbox.hidden = false;
    input.setAttribute('aria-expanded', 'true');
  }

  function close() {
    listbox.hidden = true;
    input.setAttribute('aria-expanded', 'false');
    setActive(-1);
  }

  function setActive(index) {
    const previous = listbox.querySelector('.is-active');
    if (previous) {
      previous.classList.remove('is-active');
      previous.setAttribute('aria-selected', 'false');
    }
    active = index;
    const current = index >= 0 ? document.getElementById('city-option-' + index) : null;
    if (current) {
      current.classList.add('is-active');
      current.setAttribute('aria-selected', 'true');
      current.scrollIntoView({ block: 'nearest' });
      input.setAttribute('aria-activedescendant', current.id);
    } else {
      input.removeAttribute('aria-activedescendant');
    }
  }

  function choose(index) {
    input.value = shown[index].name;
    close();
  }

  input.addEventListener('input', () => render(false));
  input.addEventListener('focus', () => render(true));
  input.addEventListener('click', () => { if (listbox.hidden) render(true); });
  input.addEventListener('blur', close);

  input.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (listbox.hidden) render(true);
      if (!shown.length) return;
      const step = event.key === 'ArrowDown' ? 1 : -1;
      setActive((active + step + shown.length) % shown.length);
    } else if (event.key === 'Enter' && !listbox.hidden && active >= 0) {
      event.preventDefault(); // подставить город, а не отправить форму
      choose(active);
    } else if (event.key === 'Escape' && !listbox.hidden) {
      event.preventDefault();
      event.stopPropagation(); // первый Esc сворачивает список, второй — закрывает окно
      close();
    }
  });

  // mousedown, а не click: иначе поле теряет фокус и список закрывается раньше выбора.
  listbox.addEventListener('mousedown', (event) => {
    event.preventDefault();
    const item = event.target.closest('[role="option"]');
    if (item) choose(Number(item.dataset.index));
  });

  modal.addEventListener('shown.bs.modal', () => input.focus());
  modal.addEventListener('hidden.bs.modal', () => {
    input.value = input.defaultValue; // «Отмена» не оставляет недописанный текст до следующего открытия
    close();
  });
})();
