// Версия для слабовидящих: размер текста, цветовая схема, интервал, изображения.
// Настройки хранятся в localStorage под ключом «a11y» и ставятся атрибутами на <html>
// ещё в <head> (см. base.html), здесь — только панель и кнопка в меню.
(function () {
  const root = document.documentElement;
  const panel = document.getElementById('a11y-panel');
  const toggle = document.querySelector('[data-a11y-toggle]');
  if (!panel || !toggle) return;

  const DEFAULTS = { size: '100', scheme: 'normal', spacing: 'normal', images: 'on' };
  const ATTRS = { size: 'data-a11y-size', scheme: 'data-a11y-scheme', spacing: 'data-a11y-spacing', images: 'data-a11y-images' };

  function load() {
    try { return Object.assign({}, DEFAULTS, JSON.parse(localStorage.getItem('a11y') || '{}')); } catch (error) { return { ...DEFAULTS }; }
  }

  function isActive(settings) {
    return Object.keys(DEFAULTS).some((key) => settings[key] !== DEFAULTS[key]);
  }

  function apply(settings) {
    Object.entries(ATTRS).forEach(([key, attr]) => {
      if (settings[key] === DEFAULTS[key]) root.removeAttribute(attr);
      else root.setAttribute(attr, settings[key]);
    });
    panel.querySelectorAll('[data-a11y-set]').forEach((button) => {
      const [key, value] = button.dataset.a11ySet.split(':');
      button.setAttribute('aria-pressed', String(settings[key] === value));
    });
    toggle.setAttribute('aria-pressed', String(isActive(settings)));
  }

  function save(settings) {
    try {
      if (isActive(settings)) localStorage.setItem('a11y', JSON.stringify(settings));
      else localStorage.removeItem('a11y');
    } catch (error) { /* настройки просто не запомнятся */ }
  }

  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
  }

  let settings = load();
  apply(settings);
  setOpen(isActive(settings));

  toggle.addEventListener('click', () => {
    setOpen(panel.hidden);
    if (!panel.hidden) panel.querySelector('[data-a11y-set]').focus();
  });

  panel.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.hasAttribute('data-a11y-reset')) {
      settings = { ...DEFAULTS };
      save(settings);
      apply(settings);
      setOpen(false);
      toggle.focus();
      return;
    }
    if (button.hasAttribute('data-a11y-close')) {
      setOpen(false);
      toggle.focus();
      return;
    }
    const [key, value] = (button.dataset.a11ySet || '').split(':');
    if (!key) return;
    settings[key] = value;
    save(settings);
    apply(settings);
  });
})();
