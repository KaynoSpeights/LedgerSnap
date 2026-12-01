def test_authenticated_application_pages_render(logged_in):
    for path in ("/dashboard", "/transactions/", "/receipts/", "/assistant/", "/inventory/", "/budgets/", "/analytics/", "/settings/"):
        response = logged_in.get(path)
        assert response.status_code == 200, path


def test_daily_csv_requires_review_before_saving(app, logged_in):
    import io
    response = logged_in.post("/transactions/daily-upload", data={
        "file": (io.BytesIO(b"date,description,amount,type,category\n2026-11-01,Sale,40,income,Sales\n"), "day.csv"),
    }, content_type="multipart/form-data")
    assert response.status_code == 200
    assert b"Confirm and save all" in response.data
    assert b"Python-calculated net total" in response.data


def test_daily_csv_data_is_safe_in_inline_script(app, logged_in):
    import io

    response = logged_in.post("/transactions/daily-upload", data={
        "file": (
            io.BytesIO(b'date,description,amount,type,category\n2026-11-01,"</script><script>alert(1)</script>",1,income,Sales\n'),
            "day.csv",
        ),
    }, content_type="multipart/form-data")
    assert response.status_code == 200
    assert b"\\u003c/script\\u003e" in response.data


def test_receipt_is_not_saved_until_review_confirmation(app, logged_in, tmp_path):
    import io

    from extensions import db
    from models import Receipt, Transaction

    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    response = logged_in.post("/receipts/upload", data={
        "file": (io.BytesIO(b"%PDF-1.4 test receipt"), "receipt.pdf"),
    }, content_type="multipart/form-data")
    assert response.status_code == 200
    assert b"Enter receipt details manually" in response.data
    with app.app_context():
        assert Transaction.query.count() == 0
    with logged_in.session_transaction() as session:
        stored = session["pending_receipt"]
        assert session["pending_receipt_business_id"]
    response = logged_in.post("/receipts/confirm", data={
        "stored": stored, "original": "receipt.pdf", "supplier": "Paper Co",
        "category": "Supplies", "total": "18.25", "tax": "1.25",
        "receipt_date": "2026-11-02", "extracted_data": "{}",
    })
    assert response.status_code == 302
    with app.app_context():
        assert Transaction.query.count() == 1
        assert str(Transaction.query.one().amount) == "18.25"
        assert Receipt.query.one().supplier == "Paper Co"


def test_daily_total_recalculates_using_decimal(app, logged_in):
    import json

    response = logged_in.post("/transactions/daily-total", data={
        "rows": json.dumps([
            {"kind": "income", "amount": "0.10"},
            {"kind": "expense", "amount": "0.03"},
        ]),
    })
    assert response.status_code == 200
    assert response.json["net_total"] == "0.07"


def test_daily_review_confirmation_saves_all_rows(app, logged_in):
    import json
    from decimal import Decimal

    from models import Transaction

    response = logged_in.post("/transactions/daily-confirm", data={
        "rows": json.dumps([
            {"date": "2026-11-02", "description": "Sale", "kind": "income", "category": "Sales", "amount": "20.00"},
            {"date": "2026-11-02", "description": "Packaging", "kind": "expense", "category": "Supplies", "amount": "3.25"},
        ]),
    })
    assert response.status_code == 302
    with app.app_context():
        assert Transaction.query.count() == 2
        assert sum((row.amount for row in Transaction.query.all()), Decimal("0.00")) == Decimal("23.25")


def test_daily_review_rejects_malformed_rows(app, logged_in):
    import json

    from models import Transaction

    response = logged_in.post("/transactions/daily-confirm", data={"rows": json.dumps(["not an object"])})
    assert response.status_code == 302
    with app.app_context():
        assert Transaction.query.count() == 0


def test_analytics_csv_uses_records_and_exports(app, logged_in):
    from datetime import date

    logged_in.post("/transactions/save", data={
        "kind": "income", "description": "Invoice", "category": "Sales",
        "amount": "25.10", "transaction_date": date.today().isoformat(),
    })
    response = logged_in.get("/analytics/?format=csv")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"25.10" in response.data


def test_dashboard_displays_database_calculations(app, logged_in):
    from datetime import date

    today = date.today().isoformat()
    logged_in.post("/transactions/save", data={
        "kind": "income", "description": "Client payment", "category": "Sales",
        "amount": "12.30", "transaction_date": today,
    })
    logged_in.post("/transactions/save", data={
        "kind": "expense", "description": "Supplies", "category": "Supplies",
        "amount": "2.10", "transaction_date": today,
    })
    response = logged_in.get("/dashboard")
    assert response.status_code == 200
    assert b"USD 12.30" in response.data
    assert b"USD 2.10" in response.data
    assert b"USD 10.20" in response.data


def test_business_settings_update_profile(app, logged_in, user):
    from extensions import db
    from models import User

    response = logged_in.post("/settings/", data={"name": "Northstar & Co", "currency": "CAD"})
    assert response.status_code == 302
    with app.app_context():
        account = db.session.get(User, user)
        assert account.business.name == "Northstar & Co"
        assert account.business.currency == "CAD"


def test_receipt_image_extraction_is_review_only(app, logged_in, monkeypatch, tmp_path):
    import io

    from extensions import db
    from models import Transaction
    import routes.receipts as receipt_routes

    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    monkeypatch.setitem(app.config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(receipt_routes, "extract_receipt", lambda *args: {
        "supplier": "Paper Co", "date": "2026-11-02", "total": "18.25",
        "tax": "1.25", "category": "Supplies", "items": ["Paper"],
    })
    response = logged_in.post("/receipts/upload", data={
        "file": (io.BytesIO(b"\x89PNG\r\n\x1a\nreceipt image"), "receipt.png"),
    }, content_type="multipart/form-data")
    assert response.status_code == 200
    assert b"Paper Co" in response.data
    assert b"18.25" in response.data
    with app.app_context():
        assert Transaction.query.count() == 0


def test_staged_receipt_cannot_cross_business_after_logout(app, logged_in, tmp_path):
    import io

    from extensions import db
    from models import Business, Receipt, Transaction, User

    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    logged_in.post("/receipts/upload", data={
        "file": (io.BytesIO(b"%PDF-1.4 receipt"), "receipt.pdf"),
    }, content_type="multipart/form-data")
    with logged_in.session_transaction() as session:
        stored = session["pending_receipt"]
    with app.app_context():
        other = User(email="different@example.com")
        other.set_password("secure-pass")
        other.business = Business(name="Different Business")
        db.session.add(other)
        db.session.commit()
    logged_in.post("/logout")
    logged_in.post("/login", data={"email": "different@example.com", "password": "secure-pass"})
    logged_in.post("/receipts/confirm", data={
        "stored": stored, "original": "receipt.pdf", "supplier": "Paper Co",
        "category": "Supplies", "total": "18.25", "receipt_date": "2026-11-02",
        "extracted_data": "{}",
    })
    with app.app_context():
        assert Receipt.query.count() == 0
        assert Transaction.query.count() == 0


def test_sqlite_records_persist_between_app_instances(tmp_path):
    from app import create_app
    from config import TestConfig
    from models import User

    class PersistentConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = "sqlite:///" + str(tmp_path / "persistent.sqlite")
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    first_app = create_app(PersistentConfig)
    response = first_app.test_client().post("/register", data={
        "business_name": "Persistent Studio",
        "email": "persist@example.com",
        "password": "secure-pass",
    })
    assert response.status_code == 302
    second_app = create_app(PersistentConfig)
    with second_app.app_context():
        account = User.query.filter_by(email="persist@example.com").one()
        assert account.business.name == "Persistent Studio"
