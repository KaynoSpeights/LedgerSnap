from calendar import monthrange
from datetime import date
from decimal import Decimal
import secrets

from sqlalchemy import delete

from extensions import db
from models import (
    AIConversation, AIMessage, Budget, Business, InventoryItem,
    InventoryMovement, Receipt, Transaction, User,
)
from services.financial_service import budget_status, month_bounds, totals

DEMO_EMAIL = "demo@ledgersnap.example"
DEMO_BUSINESS = "Green Leaf Beauty Studio"


def _month_date(offset, day):
    today = date.today()
    if offset == 0:
        day = min(day, today.day)
    month_index = today.year * 12 + today.month - 1 + offset
    year, month = divmod(month_index, 12)
    month += 1
    return date(year, month, min(day, monthrange(year, month)[1]))


def _money(value):
    return Decimal(value).quantize(Decimal("0.01"))


def _reset_business(business):
    item_ids = [item.id for item in business.inventory_items]
    conversation_ids = [conversation.id for conversation in business.conversations]
    if item_ids:
        db.session.execute(delete(InventoryMovement).where(InventoryMovement.item_id.in_(item_ids)))
    if conversation_ids:
        db.session.execute(delete(AIMessage).where(AIMessage.conversation_id.in_(conversation_ids)))
    db.session.execute(delete(Receipt).where(Receipt.business_id == business.id))
    db.session.execute(delete(Transaction).where(Transaction.business_id == business.id))
    db.session.execute(delete(Budget).where(Budget.business_id == business.id))
    db.session.execute(delete(InventoryItem).where(InventoryItem.business_id == business.id))
    db.session.execute(delete(AIConversation).where(AIConversation.business_id == business.id))


def seed_demo_data(reset=False):
    user = User.query.filter_by(email=DEMO_EMAIL).first()
    if user and (not user.business or not user.business.is_demo):
        raise RuntimeError("The reserved demo email is already used by a non-demo account; no user data was changed.")

    business = user.business if user else None
    if business is None:
        user = User(email=DEMO_EMAIL, display_name="Jordan Williams")
        user.set_password(secrets.token_urlsafe(40))
        business = Business(
            name=DEMO_BUSINESS,
            currency="USD",
            business_type="Service-Based Business",
            description="An independent beauty and personal care business offering appointments and retail products.",
            is_demo=True,
        )
        user.business = business
        db.session.add(user)
        db.session.flush()
    else:
        business.name = DEMO_BUSINESS
        business.currency = "USD"
        business.business_type = "Service-Based Business"
        business.description = "An independent beauty and personal care business offering appointments and retail products."
        business.is_demo = True
        user.display_name = "Jordan Williams"

    existing_transactions = Transaction.query.filter_by(business_id=business.id).count()
    if existing_transactions == 32 and not reset:
        start, end = month_bounds()
        current = totals(business.id, start, end)
        budget_rows = budget_status(business.id)
        remaining = sum((row["remaining"] for row in budget_rows), Decimal("0.00"))
        budget_total = sum((row["budget"].amount for row in budget_rows), Decimal("0.00"))
        ready = (
            current["income"] == _money("8450.00")
            and current["expense"] == _money("3275.00")
            and budget_total == _money("4000.00")
            and remaining == _money("725.00")
            and len(budget_rows) == 6
            and Receipt.query.filter_by(business_id=business.id, is_demo_sample=True).count() == 4
            and InventoryItem.query.filter_by(business_id=business.id).count() == 6
        )
        if ready:
            return {
                "business_id": business.id,
                "user_id": user.id,
                "transaction_count": existing_transactions,
                "month": start.strftime("%Y-%m"),
                "revenue": current["income"],
                "expenses": current["expense"],
                "profit": current["profit"],
                "budget": budget_total,
                "remaining_budget": remaining,
                "reset": False,
            }

    _reset_business(business)
    db.session.flush()
    month = date.today().strftime("%Y-%m")

    # Current-month income is $8,450.00 and expense is $3,275.00.
    current_records = [
        ("income", "Hair appointment", "Services", "85.00", 2),
        ("income", "Beauty service", "Services", "120.00", 4),
        ("income", "Product sale", "Sales", "35.00", 5),
        ("income", "Customer appointment", "Services", "95.00", 7),
        ("income", "Premium service", "Services", "150.00", 9),
        ("income", "Color and treatment appointments", "Services", "680.00", 11),
        ("income", "Weekend appointment block", "Services", "850.00", 13),
        ("income", "Bridal styling appointments", "Services", "1025.00", 16),
        ("income", "Monthly service packages", "Services", "2410.00", 20),
        ("income", "Studio appointments and retail", "Sales", "3000.00", 25),
        ("expense", "Beauty supplies", "Supplies", "120.00", 3),
        ("expense", "Beauty supply store restock", "Supplies", "120.00", 8),
        ("expense", "Professional color supplies", "Supplies", "120.00", 14),
        ("expense", "Cleaning supplies", "Supplies", "140.00", 22),
        ("expense", "Product inventory", "Inventory", "250.00", 4),
        ("expense", "Retail product inventory", "Inventory", "250.00", 12),
        ("expense", "Shampoo and conditioner inventory", "Inventory", "250.00", 24),
        ("expense", "Marketing", "Marketing", "100.00", 6),
        ("expense", "Local promotion", "Marketing", "100.00", 18),
        ("expense", "Utilities", "Utilities", "175.00", 10),
        ("expense", "Internet and utilities", "Utilities", "150.00", 23),
        ("expense", "Studio rent", "Rent", "900.00", 1),
        ("expense", "Styling equipment", "Other Expenses", "300.00", 15),
        ("expense", "Equipment maintenance", "Other Expenses", "300.00", 27),
    ]
    transactions = []
    for kind, description, category, amount, day in current_records:
        transaction = Transaction(
            business_id=business.id, kind=kind, description=description,
            category=category, amount=_money(amount), transaction_date=_month_date(0, day),
        )
        db.session.add(transaction)
        transactions.append(transaction)

    historical_records = [
        (-1, "Previous month appointments", "income", "Services", "3250.00", 8),
        (-1, "Previous month retail sales", "income", "Sales", "640.00", 21),
        (-1, "Previous month rent", "expense", "Rent", "900.00", 1),
        (-2, "Previous month product supplies", "expense", "Supplies", "460.00", 15),
        (-2, "Autumn beauty appointments", "income", "Services", "2875.00", 12),
        (-2, "Autumn product sales", "income", "Sales", "520.00", 26),
        (-3, "Studio utilities", "expense", "Utilities", "310.00", 7),
        (-4, "Retail inventory restock", "expense", "Inventory", "720.00", 18),
    ]
    for offset, description, kind, category, amount, day in historical_records:
        db.session.add(Transaction(
            business_id=business.id, kind=kind, description=description,
            category=category, amount=_money(amount), transaction_date=_month_date(offset, day),
        ))

    budgets = [
        ("Supplies", "500.00"),
        ("Inventory", "750.00"),
        ("Marketing", "300.00"),
        ("Utilities", "400.00"),
        ("Rent", "1000.00"),
        ("Other Expenses", "1050.00"),
    ]
    for category, amount in budgets:
        db.session.add(Budget(
            business_id=business.id, category=category,
            amount=_money(amount), month=month,
        ))

    stock = [
        ("Shampoo", "Product for sale", "18", "5", "12.00", "bottles"),
        ("Conditioner", "Product for sale", "12", "5", "12.00", "bottles"),
        ("Hair Oil", "Product for sale", "8", "4", "9.50", "bottles"),
        ("Gloves", "Business supply", "3", "10", "0.35", "boxes"),
        ("Towels", "Business supply", "15", "5", "4.00", "pieces"),
        ("Styling Products", "Business supply", "7", "5", "8.00", "units"),
    ]
    for name, category, quantity, threshold, unit_cost, unit in stock:
        db.session.add(InventoryItem(
            business_id=business.id, name=name, category=category,
            quantity=_money(quantity), low_stock_threshold=_money(threshold),
            unit_cost=_money(unit_cost), unit=unit,
        ))

    db.session.flush()
    by_description = {transaction.description: transaction for transaction in transactions}
    sample_receipts = [
        ("DEMO SAMPLE - Beauty supply store.pdf", "Pro Beauty Supply", "Beauty supply store restock", "120.00", "12.00", ["Color bowls", "Developer", "Brushes"]),
        ("DEMO SAMPLE - Cleaning supplies.pdf", "Fresh & Clean Wholesale", "Cleaning supplies", "140.00", "10.50", ["Surface cleaner", "Disinfectant", "Gloves"]),
        ("DEMO SAMPLE - Product inventory.pdf", "Botanical Beauty Wholesale", "Product inventory", "250.00", "20.00", ["Shampoo", "Conditioner", "Hair oil"]),
        ("DEMO SAMPLE - Equipment purchase.pdf", "Studio Equipment Co.", "Styling equipment", "300.00", "24.00", ["Professional dryer", "Styling tools"]),
    ]
    for filename, supplier, description, total, tax, items in sample_receipts:
        transaction = by_description[description]
        db.session.add(Receipt(
            business_id=business.id,
            transaction_id=transaction.id,
            original_name=filename,
            stored_name="demo-sample-only",
            supplier=supplier,
            receipt_date=transaction.transaction_date,
            total=_money(total),
            tax=_money(tax),
            extracted_data={"items": items},
            is_demo_sample=True,
        ))

    # Prompts are displayed as suggestions; no assistant response is fabricated or seeded.
    db.session.commit()
    return {
        "business_id": business.id,
        "user_id": user.id,
        "transaction_count": len(current_records) + len(historical_records),
        "month": month,
        "revenue": _money("8450.00"),
        "expenses": _money("3275.00"),
        "profit": _money("5175.00"),
        "budget": sum((_money(amount) for _, amount in budgets), Decimal("0.00")),
        "remaining_budget": _money("725.00"),
        "reset": reset,
    }
