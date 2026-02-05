from decimal import Decimal

from django import template

register = template.Library()


def _format_inr(value):
    try:
        value = Decimal(value)
    except Exception:
        return value
    sign = "-" if value < 0 else ""
    value = abs(value)
    integer_part = int(value)
    fractional_part = int(round((value - integer_part) * 100))
    s = str(integer_part)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        s = ",".join(parts + [last3])
    return f"{sign}₹{s}.{fractional_part:02d}"


@register.filter
def inr(value):
    return _format_inr(value)
