// «Избранное» (templates/jobs/favorites.html): кнопка «Выделить все» / «Снять выделение»,
// счётчик отмеченных и подтверждение, если удаляются сразу все вакансии.
(function () {
  const bar = document.querySelector('[data-favorites]');
  if (!bar) return;
  const toggle = bar.querySelector('[data-select-all]');
  const counter = bar.querySelector('[data-selected-count]');
  const remove = bar.querySelector('[data-remove-selected]');
  const boxes = Array.from(document.querySelectorAll('input[type="checkbox"][name="vacancy"][form="favorites-form"]'));
  const max = Number(bar.dataset.maxCompared);
  if (!toggle || !boxes.length) return;

  function plural(n) {
    const mod10 = n % 10;
    const mod100 = n % 100;
    if (mod10 === 1 && mod100 !== 11) return 'вакансия';
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 'вакансии';
    return 'вакансий';
  }

  function update() {
    const checked = boxes.filter((box) => box.checked).length;
    const all = checked === boxes.length;
    toggle.textContent = all ? 'Снять выделение' : 'Выделить все';
    toggle.setAttribute('aria-pressed', String(all));
    counter.hidden = checked === 0;
    let text = 'Отмечено: ' + checked + ' ' + plural(checked) + '.';
    if (checked > max) text += ' Сравнить можно до ' + max + ' — сравним первые ' + max + ' по порядку в списке.';
    counter.textContent = text;
  }

  toggle.addEventListener('click', () => {
    const select = boxes.some((box) => !box.checked);
    boxes.forEach((box) => { box.checked = select; });
    update();
  });
  boxes.forEach((box) => box.addEventListener('change', update));

  if (remove) {
    remove.addEventListener('click', (event) => {
      const checked = boxes.filter((box) => box.checked).length;
      if (checked === boxes.length && !window.confirm('Убрать из избранного все ' + checked + ' ' + plural(checked) + '?')) {
        event.preventDefault();
      }
    });
  }

  toggle.hidden = false;
  update();
})();
