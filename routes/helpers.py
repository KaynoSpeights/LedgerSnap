from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required


def business_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.business:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def demo_write_blocked():
    if current_user.business and current_user.business.is_demo:
        flash("The demo workspace is read-only. Sign up to create and save your own business records.", "warning")
        return True
    return False


def money_value(value, allow_zero=False):
    try:
        number = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Enter a valid amount.")
    if not number.is_finite() or number > Decimal("9999999999.99"):
        raise ValueError("Amount exceeds the supported range.")
    if number < 0 or (number == 0 and not allow_zero):
        raise ValueError("Amount must be greater than zero.")
    return number


def parse_date(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("Enter a valid date.")
