// Опросник «Подбор работы»: показывает вопросы по одному.
// Без JavaScript все вопросы видны сразу и форма работает так же.
(function () {
  const form = document.querySelector('[data-quiz]');
  if (!form) return;

  const steps = Array.from(form.querySelectorAll('[data-step]'));
  const prev = form.querySelector('[data-quiz-prev]');
  const next = form.querySelector('[data-quiz-next]');
  const submit = form.querySelector('[data-quiz-submit]');
  const progress = form.querySelector('[data-quiz-progress]');
  const bar = form.querySelector('[data-quiz-bar]');
  const counter = form.querySelector('[data-quiz-current]');
  form.querySelector('[data-quiz-total]').textContent = steps.length;
  progress.hidden = false;

  const withError = steps.findIndex((step) => step.querySelector('.invalid-feedback'));
  let current = withError === -1 ? 0 : withError;

  function show(index, focus) {
    current = index;
    steps.forEach((step, i) => { step.hidden = i !== index; });
    prev.hidden = index === 0;
    next.hidden = index === steps.length - 1;
    submit.hidden = index !== steps.length - 1;
    counter.textContent = index + 1;
    bar.style.width = `${((index + 1) / steps.length) * 100}%`;
    if (focus) {
      const field = steps[index].querySelector('input');
      if (field) field.focus();
    }
  }

  prev.addEventListener('click', () => show(current - 1, true));
  next.addEventListener('click', () => show(current + 1, true));

  // Enter в текстовом поле переходит к следующему вопросу, а не отправляет форму.
  form.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && event.target.matches('input') && current < steps.length - 1) {
      event.preventDefault();
      show(current + 1, true);
    }
  });

  show(current, false);
})();
