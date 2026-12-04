from django import template

from jobs.admin_summary import build_admin_summary
from jobs.cities import city_options as build_city_options

register = template.Library()


@register.inclusion_tag('admin/_summary.html')
def admin_summary():
    """Блок сводки на главной странице админки."""
    return build_admin_summary()


@register.simple_tag
def city_options():
    """Города для списка в окне «Ваш город» (см. jobs/cities.py, static/js/city.js)."""
    return build_city_options()


@register.filter
def ru_plural(value, forms):
    """Склоняет слово после числа: {{ n }} {{ n|ru_plural:"вакансия,вакансии,вакансий" }}."""
    try:
        number = abs(int(value))
    except (TypeError, ValueError):
        return ''
    one, few, many = [form.strip() for form in forms.split(',')]
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many
