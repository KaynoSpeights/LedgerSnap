import uuid

from flask import Blueprint, flash, jsonify, render_template, request
from flask_login import current_user
from flask import session

from extensions import db
from models import AIConversation, AIMessage
from routes.helpers import business_required
from services.ai_service import answer_question, financial_context, interpret_transaction

bp = Blueprint("assistant", __name__, url_prefix="/assistant")


@bp.get("/")
@business_required
def index():
    if current_user.business.is_demo:
        token = session.get("demo_ai_session")
        conversation = AIConversation.query.filter_by(
            business_id=current_user.business.id, session_token=token,
        ).first() if token else None
    else:
        conversation = AIConversation.query.filter_by(
            business_id=current_user.business.id,
        ).order_by(AIConversation.created_at.desc()).first()
    return render_template("assistant.html", conversation=conversation)


@bp.post("/ask")
@business_required
def ask():
    question = request.form.get("message", "").strip()
    if not question or len(question) > 2000:
        flash("Enter a question of up to 2,000 characters.", "error")
        return render_template("assistant.html", conversation=None), 400
    is_demo = current_user.business.is_demo
    if is_demo:
        token = session.get("demo_ai_session")
        conversation = AIConversation.query.filter_by(
            business_id=current_user.business.id, session_token=token,
        ).first() if token else None
    else:
        conversation = AIConversation.query.filter_by(
            business_id=current_user.business.id,
        ).order_by(AIConversation.created_at.desc()).first()
    if not conversation and not is_demo:
        conversation = AIConversation(business_id=current_user.business.id)
        db.session.add(conversation)
        db.session.flush()
    history = [{"role": message.role, "content": message.content} for message in conversation.messages] if conversation else []
    if conversation and not is_demo:
        db.session.add(AIMessage(conversation_id=conversation.id, role="user", content=question))
    try:
        context = financial_context(current_user.business.id)
        answer = answer_question(question, context, current_api_key(), current_model(), history=history)
        if conversation and not is_demo:
            db.session.add(AIMessage(conversation_id=conversation.id, role="assistant", content=answer))
            db.session.commit()
        if is_demo:
            if not conversation:
                token = uuid.uuid4().hex
                conversation = AIConversation(business_id=current_user.business.id, session_token=token)
                db.session.add(conversation)
                db.session.flush()
                session["demo_ai_session"] = token
            db.session.add_all([
                AIMessage(conversation_id=conversation.id, role="user", content=question),
                AIMessage(conversation_id=conversation.id, role="assistant", content=answer),
            ])
            db.session.commit()
        flash("Assistant response is based on your records for {}.".format(context["period"]), "success")
    except RuntimeError as exc:
        if not is_demo:
            db.session.rollback()
        flash(str(exc), "error")
        return render_template("assistant.html", conversation=conversation), 503
    return render_template("assistant.html", conversation=conversation)


@bp.post("/interpret")
@business_required
def interpret():
    text = request.form.get("text", "").strip()
    try:
        result = interpret_transaction(text, current_api_key(), current_model())
        return jsonify({"ok": True, "transaction": result})
    except RuntimeError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503


def current_api_key():
    from flask import current_app
    return current_app.config.get("GEMINI_API_KEY")


def current_model():
    from flask import current_app
    return current_app.config.get("GEMINI_MODEL", "gemini-3.8-flash")
