"""Слаги для адресов страниц: латиница из русского названия («Бариста, Казань» → barista-kazan).

Слаг создаётся один раз и потом не меняется, чтобы разосланные ссылки продолжали работать.
"""
from django.utils.text import slugify

TRANSLIT = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e', 'ж': 'zh', 'з': 'z',
    'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r',
    'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}

# Слаги, совпадающие с адресами сайта (/vacancies/new/), заняты.
RESERVED = {'new'}


def transliterate(text):
    return ''.join(TRANSLIT.get(char, char) for char in (text or '').lower())


def make_slug(text, fallback, max_length):
    slug = slugify(transliterate(text))[:max_length].strip('-')
    # Пустой или чисто цифровой слаг путался бы со старыми адресами по номеру.
    if not slug or slug.isdigit():
        slug = f'{fallback}-{slug}'.strip('-')
    return slug


def unique_slug(queryset, text, fallback, max_length, exclude_pk=None):
    """Слаг, которого ещё нет в queryset: при совпадении добавляется -2, -3…"""
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    base = make_slug(text, fallback, max_length)
    slug, number = base, 2
    while slug in RESERVED or queryset.filter(slug=slug).exists():
        suffix = f'-{number}'
        slug = base[:max_length - len(suffix)].rstrip('-') + suffix
        number += 1
    return slug
