from .auth import bp as auth_bp
from .main import bp as main_bp
from .transactions import bp as transactions_bp
from .receipts import bp as receipts_bp
from .inventory import bp as inventory_bp
from .budgets import bp as budgets_bp
from .analytics import bp as analytics_bp
from .assistant import bp as assistant_bp
from .settings import bp as settings_bp


def register_routes(app):
    for blueprint in (auth_bp, main_bp, transactions_bp, receipts_bp, inventory_bp, budgets_bp, analytics_bp, assistant_bp, settings_bp):
        app.register_blueprint(blueprint)
