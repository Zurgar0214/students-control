import json
import os

os.environ["APP_SKIP_AUTOCREATE"] = "1"

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.notifier import Notifier

STUDENTS = [
    {"name": "Ana Perez", "group": "DECIMO", "guardian": "Luz Perez", "phones": ["+573001234567"]},
    {"name": "Beto Gomez", "group": "NOVENO", "guardian": "Sol Gomez", "phones": ["+573109876543"]},
]


class FakeNotifier(Notifier):
    name = "fake"

    def __init__(self):
        self.calls = []
        self.ok = True

    def send(self, to, text, variables=None):
        self.calls.append((to, text))
        return (True, "id1", None) if self.ok else (False, None, "boom")


def make_settings(tmp_path, **over):
    f = tmp_path / "students.json"
    f.write_text(json.dumps(STUDENTS), encoding="utf-8")
    base = dict(username="docente", password="secreta", display_name="Maria Ejemplo",
                secret_key="k" * 32, school_name="I.E. Sara Ospina Grisales",
                students_file=str(f), database_path=str(tmp_path / "t.db"),
                app_mode="test", test_phone="+573000000000", notifier="console",
                callmebot_apikey="", twilio_sid="", twilio_token="",
                twilio_from="whatsapp:+14155238886", cookie_secure=False)
    base.update(over)
    return Settings(**base)


@pytest.fixture
def notifier():
    return FakeNotifier()


@pytest.fixture
def client(tmp_path, notifier):
    return TestClient(create_app(make_settings(tmp_path), notifier), follow_redirects=False)


@pytest.fixture
def auth(client):
    r = client.post("/login", data={"username": "docente", "password": "secreta"})
    assert r.status_code == 303
    return client
