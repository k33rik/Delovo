// Тема сайта: «Как в системе», «Светлая» или «Тёмная». Выбор — в профиле.
// Начальную тему ставит маленький скрипт в <head> (до отрисовки страницы):
// выбор из localStorage, иначе — как в настройках системы.
(function () {
  const root = document.documentElement;
  const system = window.matchMedia('(prefers-color-scheme: dark)');
  const choice = document.querySelector('[data-theme-choice]');

  function saved() {
    try {
      const value = localStorage.getItem('theme');
      return value === 'light' || value === 'dark' ? value : null;
    } catch (error) {
      return null;
    }
  }

  function apply() {
    root.setAttribute('data-bs-theme', saved() || (system.matches ? 'dark' : 'light'));
  }

  if (choice) {
    const current = saved() || 'system';
    choice.querySelector(`input[value="${current}"]`).checked = true;
    choice.addEventListener('change', (event) => {
      try {
        if (event.target.value === 'system') localStorage.removeItem('theme');
        else localStorage.setItem('theme', event.target.value);
      } catch (error) { /* выбор просто не запомнится */ }
      apply();
    });
  }

  // Пока пользователь не выбрал тему сам, следуем за настройками системы.
  system.addEventListener('change', () => { if (!saved()) apply(); });
})();
