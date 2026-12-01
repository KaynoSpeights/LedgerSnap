from decimal import Decimal

from extensions import db
from models import Budget, Transaction
from services.financial_service import budget_status, totals


def test_decimal_totals_and_profit(app, user):
    with app.app_context():
        business_id = db.session.get(__import__("models").Business, user).id
        db.session.add_all([
            Transaction(business_id=business_id, kind="income", description="Sale", category="Sales", amount=Decimal("100.10"), transaction_date=__import__("datetime").date(2026, 11, 5)),
            Transaction(business_id=business_id, kind="expense", description="Materials", category="Supplies", amount=Decimal("25.05"), transaction_date=__import__("datetime").date(2026, 11, 6)),
        ])
        db.session.commit()
        result = totals(business_id)
        assert result["income"] == Decimal("100.10")
        assert result["expense"] == Decimal("25.05")
        assert result["profit"] == Decimal("75.05")


def test_sqlite_aggregate_preserves_cent_precision(app, user):
    from datetime import date

    with app.app_context():
        business_id = db.session.get(__import__("models").Business, user).id
        db.session.add_all([
            Transaction(business_id=business_id, kind="income", description="First", category="Sales", amount=Decimal("0.10"), transaction_date=date.today()),
            Transaction(business_id=business_id, kind="income", description="Second", category="Sales", amount=Decimal("0.20"), transaction_date=date.today()),
        ])
        db.session.commit()
        assert totals(business_id)["income"] == Decimal("0.30")


def test_budget_calculation(app, user):
    with app.app_context():
        business_id = db.session.get(__import__("models").Business, user).id
        db.session.add(Budget(business_id=business_id, category="Supplies", amount=Decimal("200"), month="2026-11"))
        db.session.add(Transaction(
            business_id=business_id, kind="expense", description="Paper", category="Supplies",
            amount=Decimal("45.50"), transaction_date=__import__("datetime").date(2026, 11, 4),
        ))
        db.session.commit()
        result = budget_status(business_id, "2026-11")
        assert result[0]["spent"] == Decimal("45.50")
        assert result[0]["remaining"] == Decimal("154.50")


def test_budget_form_returns_to_selected_month(logged_in):
    response = logged_in.post("/budgets/save", data={
        "category": "Marketing", "amount": "100", "month": "2027-02",
    })
    assert response.headers["Location"].endswith("/budgets/?month=2027-02")
