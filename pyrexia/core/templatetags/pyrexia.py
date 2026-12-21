import datetime as dt

from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def percent_of(value: int, maximum: int) -> str:
    """For CSS; never localized."""
    return f"{100 * value / maximum:.1f}%"


@register.filter
def ago(at: dt.datetime) -> str:
    """The time since `at`: exact to the minute for two days, then in days."""
    minutes = int((timezone.now() - at).total_seconds() // 60)
    if minutes < 1:
        return "just now"
    hours, rest = divmod(minutes, 60)
    if hours == 0:
        return f"{minutes} min ago"
    if hours < 48:
        return f"{hours} h {rest} min ago" if rest else f"{hours} h ago"
    return f"{hours // 24} days ago"
