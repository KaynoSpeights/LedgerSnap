import os

import pytest

from app import create_app
from config import TestConfig
from extensions import db
from models import Business, User


class FixtureConfig(TestConfig):
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "test-uploads")


@pytest.fixture
def app():
    application = create_app(FixtureConfig)
    with application.app_context():
        db.drop_all()
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user(app):
    with app.app_context():
        account = User(email="owner@example.com")
        account.set_password("correct-horse")
        account.business = Business(name="Northstar Studio")
        db.session.add(account)
        db.session.commit()
        return account.id


@pytest.fixture
def logged_in(client, user):
    client.post("/login", data={"email": "owner@example.com", "password": "correct-horse"})
    return client
