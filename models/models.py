from datetime import datetime
from decimal import Decimal

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(120), nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    business = db.relationship("Business", back_populates="user", uselist=False, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256:600000")

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Business(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, unique=True)
    name = db.Column(db.String(120), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="USD")
    business_type = db.Column(db.String(80), nullable=False, default="General business")
    description = db.Column(db.Text, nullable=True)
    is_demo = db.Column(db.Boolean, nullable=False, default=False, index=True)
    user = db.relationship("User", back_populates="business")
    transactions = db.relationship("Transaction", back_populates="business", cascade="all, delete-orphan")
    receipts = db.relationship("Receipt", back_populates="business", cascade="all, delete-orphan")
    inventory_items = db.relationship("InventoryItem", back_populates="business", cascade="all, delete-orphan")
    budgets = db.relationship("Budget", back_populates="business", cascade="all, delete-orphan")
    conversations = db.relationship("AIConversation", back_populates="business", cascade="all, delete-orphan")


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    kind = db.Column(db.String(10), nullable=False)
    description = db.Column(db.String(240), nullable=False)
    category = db.Column(db.String(80), nullable=False, default="Other")
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    transaction_date = db.Column(db.Date, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    business = db.relationship("Business", back_populates="transactions")

    __table_args__ = (db.CheckConstraint("kind IN ('income', 'expense')"), db.CheckConstraint("amount > 0"))


class Receipt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey("transaction.id"), nullable=True)
    original_name = db.Column(db.String(255), nullable=False)
    stored_name = db.Column(db.String(255), nullable=False)
    supplier = db.Column(db.String(160))
    receipt_date = db.Column(db.Date)
    total = db.Column(db.Numeric(12, 2))
    tax = db.Column(db.Numeric(12, 2))
    extracted_data = db.Column(db.JSON)
    is_demo_sample = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    business = db.relationship("Business", back_populates="receipts")
    transaction = db.relationship("Transaction")


class InventoryItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(80), nullable=False, default="Supplies")
    quantity = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0"))
    unit = db.Column(db.String(32), nullable=False, default="units")
    low_stock_threshold = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0"))
    unit_cost = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0"))
    business = db.relationship("Business", back_populates="inventory_items")
    movements = db.relationship("InventoryMovement", back_populates="item", cascade="all, delete-orphan")


class InventoryMovement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("inventory_item.id"), nullable=False, index=True)
    kind = db.Column(db.String(12), nullable=False)
    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    note = db.Column(db.String(240), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    item = db.relationship("InventoryItem", back_populates="movements")


class Budget(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    category = db.Column(db.String(80), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    month = db.Column(db.String(7), nullable=False, index=True)
    business = db.relationship("Business", back_populates="budgets")

    __table_args__ = (db.UniqueConstraint("business_id", "category", "month"), db.CheckConstraint("amount > 0"))


class AIConversation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    session_token = db.Column(db.String(64), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    business = db.relationship("Business", back_populates="conversations")
    messages = db.relationship("AIMessage", back_populates="conversation", cascade="all, delete-orphan", order_by="AIMessage.created_at")


class AIMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("ai_conversation.id"), nullable=False, index=True)
    role = db.Column(db.String(12), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    conversation = db.relationship("AIConversation", back_populates="messages")
