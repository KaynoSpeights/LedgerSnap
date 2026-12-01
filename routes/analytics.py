import csv
import io
from datetime import date

from flask import Blueprint, Response, render_template, request
from flask_login import current_user
from sqlalchemy import func

from extensions import db
from models import Transaction
from routes.helpers import business_required
from services.financial_service import month_bounds, totals

bp = Blueprint("analytics", __name__, url_prefix="/analytics")


@bp.get("/")
@business_required
def index():
    start, end = month_bounds()
    category_data = db.session.query(Transaction.kind, Transaction.category, func.sum(Transaction.amount)).filter(
        Transaction.business_id == current_user.business.id,
        Transaction.transaction_date >= start,
        Transaction.transaction_date <= end,
    ).group_by(Transaction.kind, Transaction.category).all()
    months = []
    chart_months = []
    for offset in range(11, -1, -1):
        index_month = start.year * 12 + start.month - 1 - offset
        month = date(index_month // 12, index_month % 12 + 1, 1).strftime("%Y-%m")
        m_start, m_end = month_bounds(month)
        result = totals(current_user.business.id, m_start, m_end)
        months.append({"month": month, "income": result["income"], "expense": result["expense"], "profit": result["profit"]})
        chart_months.append({
            "month": month,
            "income": float(result["income"]),
            "expense": float(result["expense"]),
            "profit": float(result["profit"]),
        })
    if request.args.get("format") == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["month", "revenue", "expenses", "estimated_profit"])
        writer.writerows([[
            m["month"], format(m["income"], ".2f"),
            format(m["expense"], ".2f"), format(m["profit"], ".2f"),
        ] for m in months])
        return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=ledger-snap-analytics.csv"})
    return render_template("analytics.html", months=months, chart_months=chart_months, categories=category_data)
