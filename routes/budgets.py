from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import Budget
from routes.helpers import business_required, demo_write_blocked, money_value
from services.financial_service import budget_status

bp = Blueprint("budgets", __name__, url_prefix="/budgets")


@bp.get("/")
@business_required
def index():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    try:
        date.fromisoformat(month + "-01")
    except (ValueError, TypeError):
        month = date.today().strftime("%Y-%m")
    rows = budget_status(current_user.business.id, month)
    return render_template("budgets.html", rows=rows, month=month)


@bp.post("/save")
@business_required
def save():
    if demo_write_blocked():
        return redirect(url_for("budgets.index"))
    month = request.form.get("month", "")
    try:
        date.fromisoformat(month + "-01")
        category = request.form.get("category", "").strip()
        if not category or len(category) > 80:
            raise ValueError("Category is required.")
        amount = money_value(request.form.get("amount"))
        existing = Budget.query.filter_by(business_id=current_user.business.id, category=category, month=month).first()
        if existing:
            existing.amount = amount
        else:
            db.session.add(Budget(business_id=current_user.business.id, category=category[:80], month=month, amount=amount))
        db.session.commit()
        flash("Budget saved.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "error")
    return redirect(url_for("budgets.index", month=month if len(month) == 7 else None))
