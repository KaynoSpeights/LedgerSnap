from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import InventoryItem, InventoryMovement, Transaction
from routes.helpers import business_required, demo_write_blocked, money_value

bp = Blueprint("inventory", __name__, url_prefix="/inventory")


def owned_item(item_id):
    return InventoryItem.query.filter_by(id=item_id, business_id=current_user.business.id).first_or_404()


@bp.get("/")
@business_required
def index():
    items = InventoryItem.query.filter_by(business_id=current_user.business.id).order_by(InventoryItem.name).all()
    return render_template(
        "inventory.html",
        items=items,
        low_stock_count=sum(1 for item in items if item.quantity <= item.low_stock_threshold),
        out_of_stock_count=sum(1 for item in items if item.quantity <= 0),
    )


@bp.post("/save")
@business_required
def save():
    if demo_write_blocked():
        return redirect(url_for("inventory.index"))
    item_id = request.form.get("id")
    item = owned_item(item_id) if item_id else InventoryItem()
    try:
        name = request.form.get("name", "").strip()
        if not name:
            raise ValueError("Product name is required.")
        quantity = money_value(request.form.get("quantity", "0"), allow_zero=True)
        threshold = money_value(request.form.get("low_stock_threshold", "0"), allow_zero=True)
        cost = money_value(request.form.get("unit_cost", "0"), allow_zero=True)
        item.business_id = current_user.business.id
        item.name, item.category = name[:160], request.form.get("category", "Supplies").strip()[:80] or "Supplies"
        item.quantity, item.unit = quantity, request.form.get("unit", "units").strip()[:32] or "units"
        item.low_stock_threshold, item.unit_cost = threshold, cost
        db.session.add(item)
        db.session.commit()
        flash("Inventory item saved.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "error")
    return redirect(url_for("inventory.index"))


@bp.post("/<int:item_id>/movement")
@business_required
def movement(item_id):
    if demo_write_blocked():
        return redirect(url_for("inventory.index"))
    item = owned_item(item_id)
    try:
        kind = request.form.get("kind")
        quantity = money_value(request.form.get("quantity"))
        if kind not in ("purchase", "sale", "used"):
            raise ValueError("Choose purchase, sale, or supplies used.")
        if kind != "purchase" and quantity > item.quantity:
            raise ValueError("Quantity exceeds current stock.")
        new_quantity = item.quantity + quantity if kind == "purchase" else item.quantity - quantity
        if new_quantity > Decimal("9999999999.99"):
            raise ValueError("The resulting stock quantity exceeds the supported range.")
        purchase_cost = money_value(quantity * item.unit_cost) if kind == "purchase" and item.unit_cost else None
        proceeds = money_value(request.form.get("sale_amount")) if kind == "sale" else None
        item.quantity = item.quantity + quantity if kind == "purchase" else item.quantity - quantity
        movement = InventoryMovement(item=item, kind=kind, quantity=quantity, note=request.form.get("note", "")[:240])
        db.session.add(movement)
        if purchase_cost is not None:
            db.session.add(Transaction(
                business_id=current_user.business.id, kind="expense",
                description="Inventory purchase: " + item.name, category=item.category,
                amount=purchase_cost,
                transaction_date=date.today(),
            ))
        if kind == "sale":
            db.session.add(Transaction(
                business_id=current_user.business.id, kind="income",
                description="Inventory sale: " + item.name, category="Sales",
                amount=proceeds, transaction_date=date.today(),
            ))
        db.session.commit()
        flash("Inventory updated.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "error")
    return redirect(url_for("inventory.index"))


@bp.post("/<int:item_id>/delete")
@business_required
def delete(item_id):
    if demo_write_blocked():
        return redirect(url_for("inventory.index"))
    db.session.delete(owned_item(item_id))
    db.session.commit()
    flash("Inventory item deleted.", "success")
    return redirect(url_for("inventory.index"))
