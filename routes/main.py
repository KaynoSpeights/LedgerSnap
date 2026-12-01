from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user

from models import Transaction
from routes.helpers import business_required
from services.financial_service import dashboard_data

bp = Blueprint("main", __name__)


@bp.get("/")
def home():
    return redirect(url_for("main.dashboard") if current_user.is_authenticated else url_for("auth.login"))


@bp.get("/dashboard")
@business_required
def dashboard():
    business_id = current_user.business.id
    data = dashboard_data(business_id)
    recent = Transaction.query.filter_by(business_id=business_id).order_by(
        Transaction.transaction_date.desc(), Transaction.id.desc()
    ).limit(6).all()
    return render_template("dashboard.html", data=data, recent=recent)
