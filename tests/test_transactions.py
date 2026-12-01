from datetime import date

from extensions import db
from models import Business, Transaction, User


def test_create_edit_delete_transaction(app, logged_in, user):
    response = logged_in.post("/transactions/save", data={
        "kind": "income", "description": "Design retainer", "category": "Services",
        "amount": "1250.25", "transaction_date": "2026-11-02",
    })
    assert response.status_code == 302
    with app.app_context():
        record = Transaction.query.one()
        transaction_id = record.id
        assert str(record.amount) == "1250.25"
        assert record.business.user_id == user
    logged_in.post("/transactions/save", data={
        "id": transaction_id, "kind": "expense", "description": "Updated retainer",
        "category": "Other", "amount": "25.50", "transaction_date": "2026-11-03",
    })
    with app.app_context():
        record = db.session.get(Transaction, transaction_id)
        assert record.description == "Updated retainer"
        assert record.kind == "expense"
    logged_in.post("/transactions/{}/delete".format(transaction_id))
    with app.app_context():
        assert Transaction.query.count() == 0


def test_transaction_validation_and_user_isolation(app, logged_in):
    for bad_amount in ("-50", "NaN", "Infinity", "10000000000"):
        logged_in.post("/transactions/save", data={
            "kind": "expense", "description": "Bad amount", "category": "Other",
            "amount": bad_amount, "transaction_date": "2026-01-01",
        })
    with app.app_context():
        assert Transaction.query.count() == 0
    logged_in.post("/transactions/save", data={
        "kind": "expense", "description": "Private record", "category": "Supplies",
        "amount": "12.00", "transaction_date": "2026-01-02",
    })
    with app.app_context():
        transaction_id = Transaction.query.one().id
    with app.app_context():
        account = User(email="other@example.com")
        account.set_password("secure-pass")
        account.business = Business(name="Other Co")
        db.session.add(account)
        db.session.commit()
        assert db.session.get(Transaction, transaction_id).business_id != account.business.id
    logged_in.post("/logout")
    login_response = logged_in.post("/login", data={"email": "other@example.com", "password": "secure-pass"})
    assert login_response.headers.get("Location") == "/dashboard"
    settings_response = logged_in.get("/settings/").data
    assert b"other@example.com" in settings_response
    assert b"Other Co" in settings_response
    result = logged_in.post("/transactions/{}/delete".format(transaction_id))
    assert result.status_code == 404, result.headers.get("Location")


def test_date_filter_returns_matching_records(app, logged_in):
    logged_in.post("/transactions/save", data={
        "kind": "income", "description": "November", "category": "Sales",
        "amount": "30", "transaction_date": "2026-11-15",
    })
    response = logged_in.get("/transactions/?start=2026-11-01&end=2026-11-30")
    assert b"November" in response.data


def test_csv_export_escapes_spreadsheet_formulas(app, logged_in):
    logged_in.post("/transactions/save", data={
        "kind": "expense", "description": "=HYPERLINK(\"https://example.com\")",
        "category": "+SUM(A1:A2)", "amount": "4.20", "transaction_date": "2026-11-30",
    })
    response = logged_in.get("/transactions/export.csv")
    assert response.status_code == 200
    assert b"'=HYPERLINK" in response.data
    assert b"'+SUM" in response.data
