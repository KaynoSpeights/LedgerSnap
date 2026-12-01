import csv
import io
import json
from datetime import date
from decimal import Decimal

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import Transaction
from routes.helpers import business_required, demo_write_blocked, money_value, parse_date

bp = Blueprint("transactions", __name__, url_prefix="/transactions")
CATEGORIES = ["Sales", "Services", "Supplies", "Rent", "Payroll", "Marketing", "Travel", "Utilities", "Other"]


def owned_transaction(transaction_id):
    return Transaction.query.filter_by(id=transaction_id, business_id=current_user.business.id).first_or_404()


@bp.get("/")
@business_required
def index():
    query = Transaction.query.filter_by(business_id=current_user.business.id)
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    start, end = request.args.get("start", ""), request.args.get("end", "")
    if search:
        query = query.filter(Transaction.description.ilike("%" + search[:100] + "%"))
    if category:
        query = query.filter_by(category=category)
    if start:
        try:
            query = query.filter(Transaction.transaction_date >= parse_date(start))
        except ValueError:
            flash("Start date was invalid.", "error")
    if end:
        try:
            query = query.filter(Transaction.transaction_date <= parse_date(end))
        except ValueError:
            flash("End date was invalid.", "error")
    transactions = query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()
    return render_template("transactions.html", transactions=transactions, categories=CATEGORIES,
                           filters={"q": search, "category": category, "start": start, "end": end}, today=date.today().isoformat())


@bp.post("/save")
@business_required
def save():
    if demo_write_blocked():
        return redirect(url_for("transactions.index"))
    transaction_id = request.form.get("id")
    transaction = owned_transaction(transaction_id) if transaction_id else Transaction()
    try:
        kind = request.form.get("kind")
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "Other").strip()
        if kind not in ("income", "expense") or not description:
            raise ValueError("Enter a description and choose income or expense.")
        transaction.kind = kind
        transaction.description = description[:240]
        transaction.category = category[:80] or "Other"
        transaction.amount = money_value(request.form.get("amount"))
        transaction.transaction_date = parse_date(request.form.get("transaction_date"))
        transaction.business_id = current_user.business.id
        db.session.add(transaction)
        db.session.commit()
        flash("Transaction saved.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "error")
    return redirect(url_for("transactions.index"))


@bp.post("/<int:transaction_id>/delete")
@business_required
def delete(transaction_id):
    if demo_write_blocked():
        return redirect(url_for("transactions.index"))
    db.session.delete(owned_transaction(transaction_id))
    db.session.commit()
    flash("Transaction deleted.", "success")
    return redirect(url_for("transactions.index"))


@bp.post("/daily-upload")
@business_required
def daily_upload():
    upload = request.files.get("file")
    if not upload or not upload.filename.lower().endswith(".csv"):
        flash("Upload a CSV file with date, description, amount, type, and category columns.", "error")
        return redirect(url_for("transactions.index"))
    try:
        content = upload.stream.read().decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(content)))
        if not rows or len(rows) > 500:
            raise ValueError("The CSV must contain 1–500 transactions.")
        review = []
        total = Decimal("0.00")
        for row in rows:
            amount = money_value(row.get("amount"))
            kind = row.get("type", "").strip().lower()
            if kind not in ("income", "expense"):
                raise ValueError("Each row needs type income or expense.")
            description = row.get("description", "").strip()
            category = row.get("category", "Other").strip() or "Other"
            if not description:
                raise ValueError("Each row needs a description.")
            parsed_day = parse_date(row.get("date", ""))
            review.append({"date": parsed_day.isoformat(), "description": description[:240],
                           "amount": str(amount), "kind": kind, "category": category[:80]})
            total += amount if kind == "income" else -amount
        return render_template("daily_review.html", rows=review, total=total)
    except (ValueError, UnicodeDecodeError, csv.Error) as exc:
        flash("Could not read the CSV: " + str(exc), "error")
        return redirect(url_for("transactions.index"))


@bp.post("/daily-confirm")
@business_required
def daily_confirm():
    if demo_write_blocked():
        return redirect(url_for("transactions.index"))
    try:
        rows = json.loads(request.form.get("rows", "[]"))
        if not isinstance(rows, list) or not rows or len(rows) > 500:
            raise ValueError("No valid transactions were submitted.")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Each transaction row must be an object.")
            if row.get("kind") not in ("income", "expense") or not isinstance(row.get("description"), str) or not row["description"].strip():
                raise ValueError("Review every row before saving.")
            db.session.add(Transaction(
                business_id=current_user.business.id, kind=row["kind"],
                description=str(row["description"])[:240], category=str(row.get("category", "Other"))[:80],
                amount=money_value(row["amount"]), transaction_date=parse_date(row["date"]),
            ))
        db.session.commit()
        flash("{} transactions saved.".format(len(rows)), "success")
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        db.session.rollback()
        flash("Transactions were not saved: " + str(exc), "error")
    return redirect(url_for("transactions.index"))


@bp.post("/daily-total")
@business_required
def daily_total():
    try:
        rows = json.loads(request.form.get("rows", "[]"))
        if not isinstance(rows, list) or len(rows) > 500:
            raise ValueError("No valid transactions were submitted.")
        total = Decimal("0.00")
        for row in rows:
            if not isinstance(row, dict) or row.get("kind") not in ("income", "expense"):
                raise ValueError("Each transaction row must have a valid type.")
            amount = money_value(row.get("amount"))
            total += amount if row["kind"] == "income" else -amount
        return jsonify({"net_total": str(total)})
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return jsonify({"error": str(exc)}), 400


@bp.get("/export.csv")
@business_required
def export_csv():
    rows = Transaction.query.filter_by(business_id=current_user.business.id).order_by(Transaction.transaction_date.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["date", "type", "description", "category", "amount"])
    writer.writerows([[
        row.transaction_date.isoformat(), row.kind,
        _csv_text(row.description), _csv_text(row.category), format(row.amount, ".2f"),
    ] for row in rows])
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=transactions.csv"})


def _csv_text(value):
    value = str(value)
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
