import json
import sys
import types
from decimal import Decimal

import pytest

from services.ai_service import answer_question
from services.receipt_service import validate_receipt


def install_fake_genai(monkeypatch, response_text=None, error=None, errors=None):
    calls = []

    def generate_content(**kwargs):
        calls.append(kwargs)
        if errors:
            raise errors.pop(0)
        if error:
            raise error
        return types.SimpleNamespace(text=response_text)

    genai_module = types.ModuleType("google.genai")
    genai_module.Client = lambda: types.SimpleNamespace(
        models=types.SimpleNamespace(generate_content=generate_content),
    )
    types_module = types.ModuleType("google.genai.types")
    types_module.Part = types.SimpleNamespace(
        from_bytes=lambda data, mime_type: {"data": data, "mime_type": mime_type},
    )
    genai_module.types = types_module
    google_module = types.ModuleType("google")
    google_module.genai = genai_module
    monkeypatch.setitem(sys.modules, "google", google_module)
    monkeypatch.setitem(sys.modules, "google.genai", genai_module)
    monkeypatch.setitem(sys.modules, "google.genai.types", types_module)
    return calls


def test_ai_requires_credentials_and_does_not_fake_response():
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        answer_question("How much revenue?", {"revenue": "0.00"}, None, "test-model")


def test_ai_response_uses_client_result(monkeypatch):
    calls = install_fake_genai(monkeypatch, "Recorded revenue is $100.00.")
    answer = answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")
    assert answer == "Recorded revenue is $100.00."
    assert calls[0]["model"] == "test-model"
    assert "100.00" in calls[0]["contents"]
    assert "Current user question" in calls[0]["contents"]


def test_ai_rejects_unverified_figures(monkeypatch):
    install_fake_genai(monkeypatch, "Revenue is $100.00 and profit is $50.00.")
    with pytest.raises(RuntimeError, match="could not be verified"):
        answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")


def test_ai_handles_rate_limits_without_logging_secrets(monkeypatch, caplog):
    class RateLimitError(Exception):
        code = 429
        message = "Service temporarily overloaded; secret-key; Private question; 100.00"

    sleeps = []
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    monkeypatch.setattr("services.gemini_service.time.sleep", sleeps.append)
    install_fake_genai(
        monkeypatch, error=RateLimitError("provider response"),
    )
    with pytest.raises(RuntimeError, match="rate-limiting"):
        answer_question(
            "Private question", {"revenue": "100.00"}, "secret-key", "test-model",
        )
    assert sleeps == [1, 2]
    assert "secret-key" not in caplog.text
    assert "Private question" not in caplog.text
    assert "100.00" not in caplog.text
    assert "RateLimitError" in caplog.text
    assert "Service temporarily overloaded" in caplog.text


def test_ai_retries_transient_statuses_with_exponential_backoff(monkeypatch):
    class TemporaryError(Exception):
        def __init__(self, status):
            self.code = status
            self.message = "temporary provider error"

    calls = install_fake_genai(
        monkeypatch,
        response_text="Recorded revenue is $100.00.",
        errors=[TemporaryError(503), TemporaryError(502)],
    )
    sleeps = []
    monkeypatch.setattr("services.gemini_service.time.sleep", sleeps.append)
    result = answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")
    assert result == "Recorded revenue is $100.00."
    assert len(calls) == 3
    assert sleeps == [1, 2]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_ai_does_not_retry_permanent_errors(monkeypatch, status):
    class PermanentError(Exception):
        code = status
        message = "permanent provider error"

    calls = install_fake_genai(monkeypatch, error=PermanentError("failed"))
    sleeps = []
    monkeypatch.setattr("services.gemini_service.time.sleep", sleeps.append)
    with pytest.raises(RuntimeError) as error:
        answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")
    assert len(calls) == 1
    assert sleeps == []
    if status == 404:
        assert "GEMINI_MODEL" in str(error.value)


def test_ai_exhausted_gateway_retries_return_helpful_error(monkeypatch):
    class GatewayError(Exception):
        code = 504
        message = "gateway timeout"

    calls = install_fake_genai(monkeypatch, error=GatewayError("timeout"))
    sleeps = []
    monkeypatch.setattr("services.gemini_service.time.sleep", sleeps.append)
    with pytest.raises(RuntimeError, match="temporarily unavailable after several attempts"):
        answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")
    assert len(calls) == 3
    assert sleeps == [1, 2]


def test_ai_handles_empty_gemini_response(monkeypatch):
    install_fake_genai(monkeypatch, "  ")
    with pytest.raises(RuntimeError, match="empty response"):
        answer_question("Revenue?", {"revenue": "100.00"}, "test-key", "test-model")


@pytest.mark.parametrize("answer", [
    "Revenue was one hundred dollars.",
    "Revenue was $100.00, or 75%.",
])
def test_ai_rejects_non_numeric_or_unverified_financial_claims(monkeypatch, answer):
    install_fake_genai(monkeypatch, answer)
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

    calls = install_fake_genai(monkeypatch, json.dumps({
        "supplier": "Paper Co", "date": "2026-11-02", "total": "18.25",
        "tax": "1.25", "category": "Supplies", "items": ["Paper"],
    }))
    path = tmp_path / "receipt.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\nimage")
    result = extract_receipt(str(path), "png", "test-key", "test-model")
    assert result["total"] == "18.25"
    assert result["date"] == "2026-11-02"
    assert calls[0]["model"] == "test-model"
    assert calls[0]["contents"][1]["mime_type"] == "image/png"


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

    install_fake_genai(monkeypatch, json.dumps({
        "amount": "48.20", "kind": "expense",
        "description": "Office supplies", "category": "Supplies",
    }))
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

    monkeypatch.setitem(app.config, "GEMINI_API_KEY", None)
    response = logged_in.post("/assistant/ask", data={"message": "What was my revenue?"})
    assert response.status_code == 503
    assert b"GEMINI_API_KEY" in response.data
    with app.app_context():
        assert AIMessage.query.count() == 0


def test_assistant_retains_conversation_context(app, logged_in, monkeypatch):
    import routes.assistant as assistant_routes

    calls = []

    def fake_answer(question, context, api_key, model, history=None):
        calls.append({"question": question, "history": history or []})
        return "I can help with that."

    monkeypatch.setitem(app.config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(assistant_routes, "answer_question", fake_answer)
    first = logged_in.post("/assistant/ask", data={"message": "What is my revenue?"})
    assert first.status_code == 200
    second = logged_in.post("/assistant/ask", data={"message": "How does that compare?"})
    assert second.status_code == 200
    assert calls[1]["history"][0] == {"role": "user", "content": "What is my revenue?"}
    assert calls[1]["history"][1] == {"role": "assistant", "content": "I can help with that."}
