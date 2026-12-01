from decimal import Decimal

from extensions import db
from models import InventoryItem, InventoryMovement, Transaction


def test_inventory_movement_and_purchase_expense(app, logged_in, user):
    logged_in.post("/inventory/save", data={
        "name": "Shipping cartons", "category": "Supplies", "unit": "boxes",
        "quantity": "10", "low_stock_threshold": "2", "unit_cost": "1.25",
    })
    with app.app_context():
        item = InventoryItem.query.one()
        item_id = item.id
    logged_in.post("/inventory/{}/movement".format(item_id), data={"kind": "purchase", "quantity": "4", "note": "Restock"})
    with app.app_context():
        item = db.session.get(InventoryItem, item_id)
        assert item.quantity == Decimal("14.00")
        assert InventoryMovement.query.one().kind == "purchase"
        expense = Transaction.query.one()
        assert expense.amount == Decimal("5.00")
    logged_in.post("/inventory/{}/movement".format(item_id), data={"kind": "used", "quantity": "3"})
    with app.app_context():
        assert db.session.get(InventoryItem, item_id).quantity == Decimal("11.00")
        assert InventoryMovement.query.count() == 2
    response = logged_in.post("/inventory/{}/movement".format(item_id), data={"kind": "used", "quantity": "99"})
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(InventoryItem, item_id).quantity == Decimal("11.00")


def test_inventory_sales_require_proceeds_and_create_income(app, logged_in):
    logged_in.post("/inventory/save", data={
        "name": "Coffee bags", "category": "Products", "unit": "bags",
        "quantity": "8", "low_stock_threshold": "1", "unit_cost": "3.00",
    })
    with app.app_context():
        item_id = InventoryItem.query.one().id
    logged_in.post("/inventory/{}/movement".format(item_id), data={"kind": "sale", "quantity": "2"})
    with app.app_context():
        assert db.session.get(InventoryItem, item_id).quantity == Decimal("8.00")
        assert Transaction.query.count() == 0
    logged_in.post("/inventory/{}/movement".format(item_id), data={
        "kind": "sale", "quantity": "2", "sale_amount": "18.50",
    })
    with app.app_context():
        item = db.session.get(InventoryItem, item_id)
        assert item.quantity == Decimal("6.00")
        sale = Transaction.query.one()
        assert sale.kind == "income"
        assert sale.amount == Decimal("18.50")
        assert sale.category == "Sales"


def test_inventory_item_can_be_edited_and_deleted(app, logged_in):
    logged_in.post("/inventory/save", data={
        "name": "Labels", "category": "Supplies", "unit": "rolls",
        "quantity": "3", "low_stock_threshold": "1", "unit_cost": "2",
    })
    with app.app_context():
        item_id = InventoryItem.query.one().id
    logged_in.post("/inventory/save", data={
        "id": item_id, "name": "Shipping labels", "category": "Packaging", "unit": "packs",
        "quantity": "7", "low_stock_threshold": "2", "unit_cost": "3",
    })
    with app.app_context():
        item = db.session.get(InventoryItem, item_id)
        assert item.name == "Shipping labels"
        assert item.quantity == Decimal("7.00")
    logged_in.post("/inventory/{}/delete".format(item_id))
    with app.app_context():
        assert InventoryItem.query.count() == 0
