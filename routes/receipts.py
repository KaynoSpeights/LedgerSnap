import json
import os
import uuid
from datetime import date
from decimal import Decimal

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user
from werkzeug.utils import secure_filename

from extensions import db
from models import Receipt, Transaction
from routes.helpers import business_required, demo_write_blocked, money_value, parse_date
from services.receipt_service import validate_receipt, extract_receipt

bp = Blueprint("receipts", __name__, url_prefix="/receipts")


@bp.get("/")
@business_required
def index():
    receipts = Receipt.query.filter_by(business_id=current_user.business.id).order_by(Receipt.created_at.desc()).all()
    return render_template("receipt_auditor.html", receipts=receipts)


@bp.get("/<int:receipt_id>")
@business_required
def detail(receipt_id):
    receipt = Receipt.query.filter_by(
        id=receipt_id, business_id=current_user.business.id,
    ).first_or_404()
    return render_template("receipt_detail.html", receipt=receipt)


@bp.post("/upload")
@business_required
def upload():
    if demo_write_blocked():
        return redirect(url_for("receipts.index"))
    uploaded = request.files.get("file")
    try:
        if not uploaded or not uploaded.filename:
            raise ValueError("Choose a receipt file to upload.")
        extension = validate_receipt(uploaded)
        safe_name = secure_filename(uploaded.filename)[:180] or "receipt." + extension
        stored = uuid.uuid4().hex + "." + extension
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored)
        os.makedirs(current_app.config["UPLOAD_FOLDER"], mode=0o700, exist_ok=True)
        uploaded.save(path)
        session["pending_receipt"] = stored
        session["pending_receipt_business_id"] = current_user.business.id
        try:
            extracted = extract_receipt(
                path, extension, current_app.config.get("GEMINI_API_KEY"),
                current_app.config.get("GEMINI_MODEL", "gemini-3.8-flash"),
            )
            error = None
        except RuntimeError as exc:
            extracted, error = {}, str(exc)
        return render_template("receipt_review.html", stored=stored, original=safe_name,
                               extracted=extracted, error=error, today=date.today().isoformat())
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("receipts.index"))


@bp.post("/confirm")
@business_required
def confirm():
    if demo_write_blocked():
        return redirect(url_for("receipts.index"))
    stored = request.form.get("stored", "")
    if (
        not stored
        or stored != session.get("pending_receipt")
        or session.get("pending_receipt_business_id") != current_user.business.id
        or "/" in stored
        or "\\" in stored
        or ".." in stored
    ):
        flash("Receipt upload is invalid.", "error")
        return redirect(url_for("receipts.index"))
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored)
    if not os.path.isfile(path):
        flash("Receipt upload was not found. Please upload it again.", "error")
        return redirect(url_for("receipts.index"))
    try:
        total = money_value(request.form.get("total"))
        tax_raw = request.form.get("tax", "").strip()
        tax = money_value(tax_raw, allow_zero=True) if tax_raw else None
        receipt_day = parse_date(request.form.get("receipt_date"))
        data = json.loads(request.form.get("extracted_data", "{}"))
        transaction = Transaction(
            business_id=current_user.business.id, kind="expense",
            description=(request.form.get("supplier", "").strip() or "Receipt purchase")[:240],
            category=(request.form.get("category", "Supplies").strip() or "Supplies")[:80],
            amount=total, transaction_date=receipt_day,
        )
        db.session.add(transaction)
        db.session.flush()
        receipt = Receipt(
            business_id=current_user.business.id, transaction_id=transaction.id,
            original_name=request.form.get("original", "receipt")[:255], stored_name=stored,
            supplier=request.form.get("supplier", "").strip()[:160] or None,
            receipt_date=receipt_day, total=total, tax=tax,
            extracted_data=data if isinstance(data, dict) else {},
        )
        db.session.add(receipt)
        db.session.commit()
        session.pop("pending_receipt", None)
        session.pop("pending_receipt_business_id", None)
        flash("Receipt reviewed and saved as an expense.", "success")
    except (ValueError, json.JSONDecodeError) as exc:
        db.session.rollback()
        flash("Receipt was not saved: " + str(exc), "error")
        return redirect(url_for("receipts.index"))
    return redirect(url_for("receipts.index"))
