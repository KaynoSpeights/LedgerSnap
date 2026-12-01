from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import AIConversation, Business, User

bp = Blueprint("auth", __name__)


def _clear_demo_chat():
    token = session.get("demo_ai_session")
    if current_user.is_authenticated and current_user.business and current_user.business.is_demo and token:
        conversation = AIConversation.query.filter_by(
            business_id=current_user.business.id,
            session_token=token,
        ).first()
        if conversation:
            db.session.delete(conversation)
            db.session.commit()
    session.pop("demo_ai_session", None)


def _safe_next_url(target):
    if not target:
        return None
    redirect_url = urlsplit(target)
    if (
        redirect_url.scheme
        or redirect_url.netloc
        or not redirect_url.path.startswith("/")
        or redirect_url.path.startswith("//")
        or "\\" in target
    ):
        return None
    return target


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        if not current_user.business or not current_user.business.is_demo:
            return redirect(url_for("main.dashboard"))
        _clear_demo_chat()
        logout_user()
        session.pop("is_demo_session", None)
        session.pop("demo_ai_session", None)
        session.pop("pending_receipt", None)
        session.pop("pending_receipt_business_id", None)
        session.pop("demo_ai_session", None)
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        business_name = request.form.get("business_name", "").strip()
        if not email or "@" not in email or len(email) > 255 or len(password) < 8 or not business_name:
            flash("Enter a valid email, business name, and password with at least 8 characters.", "error")
        else:
            user = User(email=email)
            user.set_password(password)
            user.business = Business(name=business_name[:120])
            db.session.add(user)
            try:
                db.session.commit()
                login_user(user)
                return redirect(url_for("main.dashboard"))
            except IntegrityError:
                db.session.rollback()
                flash("An account with that email already exists.", "error")
    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        user = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user)
            return redirect(_safe_next_url(request.args.get("next")) or url_for("main.dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html")


@bp.post("/demo")
def demo_login():
    user = User.query.join(Business).filter(Business.is_demo.is_(True)).first()
    if not user:
        from demo_data import seed_demo_data

        try:
            seed_demo_data()
        except RuntimeError as exc:
            flash(str(exc), "error")
            return redirect(url_for("auth.login"))
        user = User.query.join(Business).filter(Business.is_demo.is_(True)).first()
    if not user:
        flash("The demo workspace has not been seeded yet. Please try again later.", "error")
        return redirect(url_for("auth.login"))
    if current_user.is_authenticated:
        _clear_demo_chat()
        logout_user()
    session.pop("pending_receipt", None)
    session.pop("pending_receipt_business_id", None)
    login_user(user, remember=False, fresh=True)
    session["is_demo_session"] = True
    return redirect(url_for("main.dashboard"))


@bp.post("/logout")
def logout():
    _clear_demo_chat()
    logout_user()
    session.pop("pending_receipt", None)
    session.pop("pending_receipt_business_id", None)
    session.pop("is_demo_session", None)
    return redirect(url_for("auth.login"))
