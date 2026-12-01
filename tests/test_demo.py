from datetime import date, timedelta
from decimal import Decimal

from demo_data import DEMO_EMAIL, seed_demo_data
from extensions import db
from models import AIMessage, Budget, Business, InventoryItem, Receipt, Transaction, User
from services.ai_service import financial_context
from services.financial_service import budget_status, dashboard_data, totals


def test_demo_seed_matches_financial_targets_and_is_repeatable(app):
    with app.app_context():
        result = seed_demo_data()
        user = User.query.filter_by(email=DEMO_EMAIL).one()
        business = user.business
        start = date.today().replace(day=1)
        current = totals(business.id, start)
        dashboard = dashboard_data(business.id)
        context = financial_context(business.id)

        assert business.name == "Green Leaf Beauty Studio"
        assert business.business_type == "Service-Based Business"
        assert business.description == "An independent beauty and personal care business offering appointments and retail products."
        assert business.currency == "USD"
        assert business.is_demo is True
        assert user.display_name == "Jordan Williams"
        assert current["income"] == Decimal("8450.00")
        assert current["expense"] == Decimal("3275.00")
        assert current["profit"] == Decimal("5175.00")
        assert sum((row["budget"].amount for row in dashboard["budget_rows"]), Decimal("0.00")) == Decimal("4000.00")
        assert dashboard["budget_remaining"] == Decimal("725.00")
        assert result["transaction_count"] == 32
        assert Transaction.query.filter_by(business_id=business.id).count() == 32
        assert Receipt.query.filter_by(business_id=business.id, is_demo_sample=True).count() == 4
        assert InventoryItem.query.filter_by(business_id=business.id).count() == 6
        assert AIMessage.query.join(AIMessage.conversation).filter_by(business_id=business.id).count() == 0
        assert any(item.name == "Gloves" for item in dashboard["inventory_alerts"])
        assert context["expenses_by_category"]["Rent"] == "900.00"
        assert any(item["name"] == "Gloves" for item in context["restock_alerts"])

        repeated = seed_demo_data()
        assert repeated["transaction_count"] == 32
        assert Transaction.query.filter_by(business_id=business.id).count() == 32
        assert Budget.query.filter_by(business_id=business.id).count() == 6

        prior_month_end = date.today() - timedelta(days=date.today().day)
        for transaction in Transaction.query.filter_by(business_id=business.id).all():
            if transaction.transaction_date >= start:
                transaction.transaction_date = prior_month_end
        db.session.commit()
        refreshed = seed_demo_data()
        refreshed_totals = totals(business.id, start)
        assert refreshed["transaction_count"] == 32
        assert refreshed_totals["income"] == Decimal("8450.00")
        assert refreshed_totals["expense"] == Decimal("3275.00")


def test_demo_button_logs_in_and_account_is_read_only(app, client):
    with app.app_context():
        seed_demo_data()
        business_id = Business.query.filter_by(is_demo=True).one().id
        original_count = Transaction.query.filter_by(business_id=business_id).count()

    login_response = client.post("/demo")
    assert login_response.status_code == 302
    assert login_response.headers["Location"].endswith("/dashboard")
    for path in ("/dashboard", "/transactions/", "/receipts/", "/assistant/", "/inventory/", "/budgets/", "/analytics/", "/settings/"):
        assert client.get(path).status_code == 200

    client.post("/transactions/save", data={
        "kind": "income", "description": "Attempted demo edit", "category": "Sales",
        "amount": "500", "transaction_date": date.today().isoformat(),
    })
    client.post("/inventory/save", data={
        "name": "Attempted new item", "quantity": "10", "low_stock_threshold": "1",
        "unit_cost": "2", "category": "Supplies",
    })
    with app.app_context():
        existing_transaction_id = Transaction.query.filter_by(business_id=business_id).first().id
        existing_item_id = InventoryItem.query.filter_by(business_id=business_id).first().id
    client.post("/transactions/{}/delete".format(existing_transaction_id))
    client.post("/receipts/upload", data={})
    client.post("/inventory/{}/movement".format(existing_item_id), data={"kind": "sale", "quantity": "1", "sale_amount": "10.00"})
    client.post("/budgets/save", data={"category": "Sales", "amount": "200", "month": date.today().strftime("%Y-%m")})
    client.post("/settings/", data={"name": "Changed Demo", "currency": "CAD"})
    with app.app_context():
        business = db.session.get(Business, business_id)
        assert business.name == "Green Leaf Beauty Studio"
        assert business.currency == "USD"
        assert Transaction.query.filter_by(business_id=business_id).count() == original_count
        assert InventoryItem.query.filter_by(business_id=business_id).count() == 6
        assert Budget.query.filter_by(business_id=business_id).count() == 6


def test_demo_visitor_can_open_registration_page(client, app):
    with app.app_context():
        seed_demo_data()
    client.post("/demo")
    response = client.get("/register")
    assert response.status_code == 200
    assert b"Create a secure workspace" in response.data


def test_demo_reset_rebuilds_only_demo_business(app):
    with app.app_context():
        seed_demo_data()
        demo_business = Business.query.filter_by(is_demo=True).one()
        demo_id = demo_business.id
        normal_user = User(email="regular@example.com")
        normal_user.set_password("regular-password")
        normal_user.business = Business(name="Regular Studio")
        db.session.add(normal_user)
        db.session.flush()
        normal_business_id = normal_user.business.id
        db.session.add(Transaction(
            business_id=normal_business_id, kind="income", description="Real user's record",
            category="Sales", amount=Decimal("9.00"), transaction_date=date.today(),
        ))
        db.session.commit()

        seed_demo_data(reset=True)
        assert Transaction.query.filter_by(business_id=demo_id).count() == 32
        assert Transaction.query.filter_by(business_id=normal_business_id).one().description == "Real user's record"
        offsets = sorted({
            (row.transaction_date.year, row.transaction_date.month)
            for row in Transaction.query.filter_by(business_id=demo_id).all()
        })
        assert len(offsets) >= 5


def test_demo_login_page_has_explicit_demo_action(client, app):
    with app.app_context():
        seed_demo_data()
    response = client.get("/login")
    assert b"Explore Demo Account" in response.data
    assert b"Try Ledger Snap without signing up." in response.data


def test_demo_button_seeds_the_account_when_missing(client):
    response = client.post("/demo")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 200


def test_demo_receipt_records_are_explicitly_labeled(client, app):
    with app.app_context():
        seed_demo_data()
    client.post("/demo")
    response = client.get("/receipts/")
    assert response.status_code == 200
    assert b"DEMO SAMPLE" in response.data
    assert b"DEMO SAMPLE - Beauty supply store.pdf" in response.data
    with app.app_context():
        sample = Receipt.query.filter_by(is_demo_sample=True).first()
        receipt_id = sample.id
    detail = client.get("/receipts/{}".format(receipt_id))
    assert detail.status_code == 200
    assert b"not AI-extracted" in detail.data
    assert b"not uploaded or processed by AI" in detail.data


def test_demo_assistant_answers_are_session_scoped_and_not_seeded(app, client, monkeypatch):
    import routes.assistant as assistant_routes

    with app.app_context():
        seed_demo_data()
    monkeypatch.setitem(app.config, "OPENAI_API_KEY", "test-key")
    def answer_from_db(question, context, api_key, model, history=None):
        assert context["revenue"] == "8450.00"
        assert context["estimated_profit"] == "5175.00"
        assert "Gloves" in [item["name"] for item in context["restock_alerts"]]
        return "Current recorded revenue is ${}.".format(context["revenue"])

    monkeypatch.setattr(assistant_routes, "answer_question", answer_from_db)
    client.post("/demo")
    response = client.post("/assistant/ask", data={"message": "How much revenue did my business make this month?"})
    assert response.status_code == 200
    assert b"8450.00" in response.data
    with client.session_transaction() as session:
        token = session["demo_ai_session"]
    with app.app_context():
        demo_id = Business.query.filter_by(is_demo=True).one().id
        conversation = AIMessage.query.join(AIMessage.conversation).filter_by(
            business_id=demo_id, session_token=token,
        ).order_by(AIMessage.created_at).all()
        assert [message.role for message in conversation] == ["user", "assistant"]
        assert AIMessage.query.count() == 2
    client.post("/logout")
    with client.session_transaction() as session:
        assert "demo_ai_session" not in session
    with app.app_context():
        assert AIMessage.query.count() == 0
