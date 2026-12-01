import sys
import types
import json
from decimal import Decimal

import pytest

from services.ai_service import answer_question
from services.receipt_service import validate_receipt


def test_ai_requires_credentials_and_does_not_fake_response():
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        answer_question("How much revenue?", {"revenue": "0.00"}, None, "test-model")


def test_ai_response_uses_client_result(monkeypatch):
    class FakeCompletions:
        def create(self, **kwargs):
            assert "100.00" in kwargs["messages"][0]["content"]
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="Recorded revenue is $100.00."))])

    class FakeClient:
        def __init__(self, api_key):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeClient))
    assert answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model") == "Recorded revenue is $100.00."


def test_ai_rejects_unverified_figures(monkeypatch):
    class FakeCompletions:
        def create(self, **kwargs):
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="Revenue is $100.00 and profit is $50.00."))])

    class FakeClient:
        def __init__(self, api_key):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeClient))
    with pytest.raises(RuntimeError, match="could not be verified"):
        answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")


@pytest.mark.parametrize("answer", [
    "Revenue was one hundred dollars.",
    "Revenue was $100.00, or 75%.",
])
def test_ai_rejects_non_numeric_or_unverified_financial_claims(monkeypatch, answer):
    class FakeCompletions:
        def create(self, **kwargs):
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=answer))])

    class FakeClient:
        def __init__(self, api_key):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeClient))
    with pytest.raises(RuntimeError, match="could not be verified"):
        answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")


def test_ai_verifier_does_not_whitelist_numbers_in_descriptions():
    from services.ai_service import _context_numbers

    context = {
        "revenue": "100.00",
        "largest_expenses": [{"description": "Order 8675309", "amount": "12.00"}],
    }
    assert _context_numbers(context) == {Decimal("100"), Decimal("12")}


def test_receipt_file_validation():
    receipt = types.SimpleNamespace(filename="purchase.png")
    receipt.stream = types.SimpleNamespace(read=lambda size: b"\x89PNG\r\n\x1a\n", seek=lambda position: None)
    assert validate_receipt(receipt) == "png"
    with pytest.raises(ValueError):
        validate_receipt(types.SimpleNamespace(filename="invoice.exe", stream=None))
    with pytest.raises(ValueError, match="contents"):
        validate_receipt(types.SimpleNamespace(filename="fake.png", stream=types.SimpleNamespace(
            read=lambda size: b"not an image", seek=lambda position: None,
        )))


def test_receipt_ai_extraction_parses_fields(monkeypatch, tmp_path):
    from services.receipt_service import extract_receipt

    class FakeCompletions:
        def create(self, **kwargs):
            return types.SimpleNamespace(choices=[types.SimpleNamespace(
                message=types.SimpleNamespace(content=json.dumps({
                    "supplier": "Paper Co", "date": "2026-11-02", "total": "18.25",
                    "tax": "1.25", "category": "Supplies", "items": ["Paper"],
                })),
            )])

    class FakeClient:
        def __init__(self, api_key):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeClient))
    path = tmp_path / "receipt.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\nimage")
    result = extract_receipt(str(path), "png", "test-key", "test-model")
    assert result["total"] == "18.25"
    assert result["date"] == "2026-11-02"


def test_ai_context_calculates_only_business_transactions(app, user):
    from datetime import date
    from decimal import Decimal

    from extensions import db
    from models import Business, Transaction
    from services.ai_service import financial_context

    with app.app_context():
        business_id = db.session.get(Business, user).id
        db.session.add(Transaction(
            business_id=business_id, kind="expense", description="Stock",
            category="Supplies", amount=Decimal("3.10"), transaction_date=date.today(),
        ))
        db.session.commit()
        context = financial_context(business_id)
        assert context["expenses"] == "3.10"
        assert context["expenses_by_category"]["Supplies"] == "3.10"


def test_transaction_interpretation_validates_extracted_amount(monkeypatch):
    from services.ai_service import interpret_transaction

    class FakeCompletions:
        def create(self, **kwargs):
            return types.SimpleNamespace(choices=[types.SimpleNamespace(
                message=types.SimpleNamespace(content=json.dumps({
                    "amount": "48.20", "kind": "expense",
                    "description": "Office supplies", "category": "Supplies",
                })),
            )])

    class FakeClient:
        def __init__(self, api_key):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeClient))
    result = interpret_transaction("Paid $48.20 for supplies", "test-key", "test-model")
    assert result["amount"] == "48.20"
    assert result["kind"] == "expense"


def test_voice_interpretation_route_returns_editable_transaction(logged_in, monkeypatch):
    import routes.assistant as assistant_routes

    monkeypatch.setattr(assistant_routes, "interpret_transaction", lambda text, api_key, model: {
        "amount": "48.20", "kind": "expense", "description": "Office supplies", "category": "Supplies",
    })
    response = logged_in.post("/assistant/interpret", data={"text": "Paid for office supplies"})
    assert response.status_code == 200
    assert response.json["transaction"]["amount"] == "48.20"
    assert response.json["transaction"]["kind"] == "expense"


def test_assistant_shows_service_unavailable_without_key(app, logged_in, monkeypatch):
    from models import AIMessage

    monkeypatch.setitem(app.config, "OPENAI_API_KEY", None)
    response = logged_in.post("/assistant/ask", data={"message": "What was my revenue?"})
    assert response.status_code == 503
    assert b"OPENAI_API_KEY" in response.data
    with app.app_context():
        assert AIMessage.query.count() == 0


def test_assistant_retains_conversation_context(app, logged_in, monkeypatch):
    import routes.assistant as assistant_routes

    calls = []

    def fake_answer(question, context, api_key, model, history=None):
        calls.append({"question": question, "history": history or []})
        return "I can help with that."

    monkeypatch.setitem(app.config, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(assistant_routes, "answer_question", fake_answer)
    first = logged_in.post("/assistant/ask", data={"message": "What is my revenue?"})
    assert first.status_code == 200
    second = logged_in.post("/assistant/ask", data={"message": "How does that compare?"})
    assert second.status_code == 200
    assert calls[1]["history"][0] == {"role": "user", "content": "What is my revenue?"}
    assert calls[1]["history"][1] == {"role": "assistant", "content": "I can help with that."}
