// Маска телефона «+7 999 888 77 66» для полей с атрибутом data-phone-mask.
// Принимает ввод с клавиатуры и вставку в любом виде: 8 (999) 888-77-66, +79998887766 и т. п.
(function () {
  const PREFIX = '+7 ';
  const GROUPS = [3, 3, 2, 2];

  // Цифры номера без кода страны (не больше 10).
  function nationalDigits(value) {
    let digits = value.replace(/\D/g, '');
    if (value.trim().startsWith('+7')) digits = digits.slice(1);
    // Номер целиком с 8 или 7 впереди, в том числе вставленный после «+7 ».
    if (digits.length === 11 && /^[78]/.test(digits)) digits = digits.slice(1);
    return digits.slice(0, 10);
  }

  function format(digits) {
    const parts = [];
    let start = 0;
    for (const size of GROUPS) {
      if (start >= digits.length) break;
      parts.push(digits.slice(start, start + size));
      start += size;
    }
    return PREFIX + parts.join(' ');
  }

  // Позиция курсора сразу после count-й цифры номера.
  function caretAfter(formatted, count) {
    if (count <= 0) return PREFIX.length;
    let seen = 0;
    for (let i = PREFIX.length; i < formatted.length; i += 1) {
      if (/\d/.test(formatted[i])) {
        seen += 1;
        if (seen === count) return i + 1;
      }
    }
    return formatted.length;
  }

  function digitsBeforeCaret(input) {
    const before = input.value.slice(0, input.selectionStart);
    const count = before.replace(/\D/g, '').length;
    return before.trim().startsWith('+7') ? Math.max(count - 1, 0) : count;
  }

  function apply(input, digits, caretDigits) {
    input.value = format(digits);
    if (document.activeElement === input) {
      const position = caretAfter(input.value, caretDigits);
      input.setSelectionRange(position, position);
    }
  }

  function attach(input) {
    input.addEventListener('input', () => {
      const caretDigits = digitsBeforeCaret(input);
      const digits = nationalDigits(input.value);
      apply(input, digits, Math.min(caretDigits, digits.length));
    });

    // Backspace перед пробелом удаляет предыдущую цифру, а не пробел,
    // и не даёт стереть код страны.
    input.addEventListener('keydown', (event) => {
      if (event.key !== 'Backspace' || input.selectionStart !== input.selectionEnd) return;
      const position = input.selectionStart;
      if (position <= PREFIX.length) {
        event.preventDefault();
        return;
      }
      if (/\d/.test(input.value[position - 1])) return;
      event.preventDefault();
      const caretDigits = digitsBeforeCaret(input);
      const digits = nationalDigits(input.value);
      if (caretDigits === 0) return;
      apply(input, digits.slice(0, caretDigits - 1) + digits.slice(caretDigits), caretDigits - 1);
    });

    input.addEventListener('focus', () => {
      if (!input.value) input.value = PREFIX;
    });

    if (input.value.trim()) input.value = format(nationalDigits(input.value));
  }

  document.querySelectorAll('[data-phone-mask]').forEach(attach);
})();
