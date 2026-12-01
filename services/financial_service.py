from calendar import monthrange
from datetime import date
from decimal import Decimal

from sqlalchemy import func

from extensions import db
from models import Budget, InventoryItem, Transaction

ZERO = Decimal("0.00")


def month_bounds(month=None):
    month = month or date.today().strftime("%Y-%m")
    year, number = (int(part) for part in month.split("-"))
    return date(year, number, 1), date(year, number, monthrange(year, number)[1])


def totals(business_id, start=None, end=None):
    query = db.session.query(Transaction.kind, func.sum(Transaction.amount)).filter(Transaction.business_id == business_id)
    if start:
        query = query.filter(Transaction.transaction_date >= start)
    if end:
        query = query.filter(Transaction.transaction_date <= end)
    result = {kind: amount or ZERO for kind, amount in query.group_by(Transaction.kind).all()}
    income, expense = result.get("income", ZERO), result.get("expense", ZERO)
    return {"income": income, "expense": expense, "profit": income - expense}


def budget_status(business_id, month=None):
    start, end = month_bounds(month)
    budgets = Budget.query.filter_by(business_id=business_id, month=(month or start.strftime("%Y-%m"))).all()
    rows = []
    for budget in budgets:
        spent = db.session.query(func.sum(Transaction.amount)).filter(
            Transaction.business_id == business_id,
            Transaction.kind == "expense",
            Transaction.category == budget.category,
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        ).scalar() or ZERO
        rows.append({"budget": budget, "spent": spent, "remaining": budget.amount - spent})
    return rows


def dashboard_data(business_id):
    start, end = month_bounds()
    current = totals(business_id, start, end)
    previous_start, previous_end = month_bounds(_previous_month(start))
    previous = totals(business_id, previous_start, previous_end)
    budget_rows = budget_status(business_id)
    budget_remaining = sum((row["remaining"] for row in budget_rows), ZERO)
    expenses_by_category = db.session.query(
        Transaction.category, func.sum(Transaction.amount)
    ).filter(
        Transaction.business_id == business_id,
        Transaction.kind == "expense",
        Transaction.transaction_date >= start,
        Transaction.transaction_date <= end,
    ).group_by(Transaction.category).order_by(func.sum(Transaction.amount).desc()).all()
    chart_months, revenue_series, expense_series = [], [], []
    for offset in range(5, -1, -1):
        month_start, month_end = month_bounds(_shift_month(start, -offset))
        month_totals = totals(business_id, month_start, month_end)
        chart_months.append(month_start.strftime("%b"))
        revenue_series.append(float(month_totals["income"]))
        expense_series.append(float(month_totals["expense"]))
    alerts = InventoryItem.query.filter(
        InventoryItem.business_id == business_id,
        InventoryItem.quantity <= InventoryItem.low_stock_threshold,
    ).order_by(InventoryItem.quantity.asc()).limit(5).all()
    return {
        "current": current, "previous": previous, "budget_remaining": budget_remaining,
        "budget_rows": budget_rows, "expenses_by_category": expenses_by_category,
        "chart_months": chart_months, "revenue_series": revenue_series,
        "expense_series": expense_series, "inventory_alerts": alerts,
    }


def _shift_month(value, offset):
    index = value.year * 12 + value.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1).strftime("%Y-%m")


def _previous_month(value):
    return _shift_month(value, -1)
