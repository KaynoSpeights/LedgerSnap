import json
import re
from decimal import Decimal, InvalidOperation

from services.financial_service import budget_status, month_bounds, totals
from models import InventoryItem, Transaction

_SPELLED_NUMBER_AMOUNT = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|million|billion|trillion)"
    r"(?:[\s-]+(?:and\s+)?(?:zero|one|two|three|four|five|six|seven|"
    r"eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|"
    r"seventy|eighty|ninety|hundred|thousand|million|billion|trillion)){0,6}"
    r"\s+(?:dollars?|USD|CAD|EUR|GBP|percent)\b",
    re.IGNORECASE,
)


def financial_context(business_id):
    start, end = month_bounds()
    current = totals(business_id, start, end)
    largest = Transaction.query.filter_by(business_id=business_id, kind="expense").filter(
        Transaction.transaction_date >= start, Transaction.transaction_date <= end
    ).order_by(Transaction.amount.desc()).limit(5).all()
    category_totals = {}
    for transaction in Transaction.query.filter_by(business_id=business_id, kind="expense").filter(
        Transaction.transaction_date >= start, Transaction.transaction_date <= end
    ).all():
        category_totals[transaction.category] = category_totals.get(transaction.category, Decimal("0.00")) + transaction.amount
    budgets = [{
        "category": row["budget"].category,
        "limit": str(row["budget"].amount),
        "spent": str(row["spent"]),
        "remaining": str(row["remaining"]),
    } for row in budget_status(business_id)]
    low_stock_items = InventoryItem.query.filter(
        InventoryItem.business_id == business_id,
        InventoryItem.quantity <= InventoryItem.low_stock_threshold,
    ).order_by(InventoryItem.quantity.asc()).all()
    return {
        "period": start.strftime("%B %Y"),
        "revenue": str(current["income"]),
        "expenses": str(current["expense"]),
        "estimated_profit": str(current["profit"]),
        "largest_expenses": [{"description": t.description, "amount": str(t.amount), "category": t.category} for t in largest],
        "expenses_by_category": {category: str(amount) for category, amount in category_totals.items()},
        "budgets": budgets,
        "restock_alerts": [{
            "name": item.name,
            "quantity": str(item.quantity),
            "unit": item.unit,
            "minimum_stock": str(item.low_stock_threshold),
        } for item in low_stock_items],
    }


def answer_question(question, context, api_key, model, history=None):
    if not api_key:
        raise RuntimeError("The AI assistant is unavailable until OPENAI_API_KEY is configured.")
    try:
        from openai import OpenAI
        messages = [
            {"role": "system", "content": "You are LedgerSnap's financial assistant. Answer from the supplied business data only. Never invent or estimate figures. If a requested figure is absent, say it is not available in the records. When stating a number, use digits and an exact figure from the financial data; do not spell out numbers or invent percentages. The data is JSON: " + json.dumps(context)},
        ]
        for message in (history or [])[-10:]:
            if message.get("role") in ("user", "assistant") and isinstance(message.get("content"), str):
                messages.append({"role": message["role"], "content": message["content"][:2000]})
        messages.append({"role": "user", "content": question})
        response = OpenAI(api_key=api_key).chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=500,
        )
        answer = response.choices[0].message.content
        if not answer:
            raise RuntimeError("The AI service returned an empty response.")
        if _SPELLED_NUMBER_AMOUNT.search(answer):
            raise RuntimeError("The AI response included a spelled-out figure that could not be verified against your records. Please ask again or review the Analytics page.")
        permitted = _context_numbers(context)
        for token in re.findall(r"(?<![A-Za-z])[-+]?\$?\d[\d,]*(?:\.\d+)?%?", answer):
            if token.endswith("%"):
                raise RuntimeError("The AI response included a percentage that could not be verified against your records. Please ask again or review the Analytics page.")
            number = token.replace("$", "").replace(",", "").replace("%", "")
            try:
                value = Decimal(number).normalize()
            except InvalidOperation:
                continue
            if value not in permitted:
                raise RuntimeError("The AI response included a figure that could not be verified against your records. Please ask again or review the Analytics page.")
        return answer
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("The AI assistant could not reach the service. Your financial records are unchanged.") from exc


def _context_numbers(context):
    permitted = set()

    def add_amount(value):
        try:
            permitted.add(Decimal(str(value)).normalize())
        except InvalidOperation:
            return

    for field in ("revenue", "expenses", "estimated_profit"):
        if field in context:
            add_amount(context[field])
    for budget in context.get("budgets", []):
        for field in ("limit", "spent", "remaining"):
            if field in budget:
                add_amount(budget[field])
    for expense in context.get("largest_expenses", []):
        if "amount" in expense:
            add_amount(expense["amount"])
    for amount in context.get("expenses_by_category", {}).values():
        add_amount(amount)
    for item in context.get("restock_alerts", []):
        add_amount(item["quantity"])
        add_amount(item["minimum_stock"])
    return permitted


def interpret_transaction(text, api_key, model):
    if not api_key:
        raise RuntimeError("AI interpretation is unavailable until OPENAI_API_KEY is configured.")
    try:
        from openai import OpenAI
        response = OpenAI(api_key=api_key).chat.completions.create(
            model=model, response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": 'Extract one transaction as JSON with amount (positive decimal string), kind (income or expense), description, category. Never guess missing amounts; use null.'},
                {"role": "user", "content": text},
            ], max_tokens=180,
        )
        result = json.loads(response.choices[0].message.content or "{}")
        if not isinstance(result, dict):
            raise RuntimeError("The AI returned transaction data in an invalid format.")
        if result.get("kind") not in ("income", "expense") or not result.get("amount") or not result.get("description"):
            raise RuntimeError("I could not identify an amount, type, and description. Please enter those details manually.")
        amount = Decimal(str(result["amount"]))
        if not amount.is_finite() or amount <= 0 or amount > Decimal("9999999999.99"):
            raise RuntimeError("The AI returned an invalid transaction amount. Please enter it manually.")
        if not isinstance(result["description"], str) or not result["description"].strip():
            raise RuntimeError("The AI returned an invalid description. Please enter it manually.")
        result["amount"] = str(amount.quantize(Decimal("0.01")))
        result["description"] = result["description"][:240]
        result["category"] = str(result.get("category") or "Other")[:80]
        return result
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("Transaction interpretation failed. Please enter the transaction manually.") from exc
