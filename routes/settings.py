from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from routes.helpers import business_required, demo_write_blocked

bp = Blueprint("settings", __name__, url_prefix="/settings")


@bp.route("/", methods=["GET", "POST"])
@business_required
def index():
    if request.method == "POST":
        if demo_write_blocked():
            return redirect(url_for("settings.index"))
        name = request.form.get("name", "").strip()
        currency = request.form.get("currency", "").upper()
        if not name or currency not in ("USD", "CAD", "EUR", "GBP", "AUD", "NZD"):
            flash("Enter a business name and supported currency.", "error")
        else:
            current_user.business.name = name[:120]
            current_user.business.currency = currency
            db.session.commit()
            flash("Business settings updated.", "success")
            return redirect(url_for("settings.index"))
    return render_template("settings.html")
