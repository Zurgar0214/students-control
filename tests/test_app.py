import sqlite3

import pytest

from app.config import ConfigError, Settings
from app.students import mask_phone, student_key
from conftest import make_settings

KEY = student_key("DECIMO", "Ana Perez")


def test_login_required(client):
    r = client.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/report").status_code == 303
    assert client.get("/report.csv?start=2026-01-01&end=2026-01-02").status_code == 303
    assert client.post(f"/arrive/{KEY}").status_code == 303
    assert client.get("/healthz").status_code == 200


def test_wrong_password(client):
    r = client.post("/login", data={"username": "docente", "password": "mala"})
    assert r.status_code == 401
    assert client.get("/").status_code == 303


def test_index_masks_phone_and_banner(auth):
    r = auth.get("/")
    assert r.status_code == 200
    assert "+57 3** *** 4567" in r.text
    assert "+573001234567" not in r.text
    assert "MODO PRUEBAS: los mensajes llegan a +57 3** *** 0000" in r.text


def test_arrive_sends_to_test_phone(auth, notifier, tmp_path):
    r = auth.post(f"/arrive/{KEY}")
    assert r.status_code == 200 and "Aviso enviado" in r.text
    assert len(notifier.calls) == 1
    to, text = notifier.calls[0]
    assert to == "+573000000000"
    assert text.startswith("[PRUEBA] Estimado(a) Luz Perez: La I.E. Sara Ospina Grisales le informa "
                           "que su hijo(a) Ana Perez llegó a clase hoy")
    assert text.endswith("con la docente Maria Ejemplo.")
    row = sqlite3.connect(tmp_path / "t.db").execute(
        "select to_phone, intended_phone, status from notifications").fetchall()
    assert row == [("+573000000000", "+573001234567", "sent")]


def test_two_test_phones(tmp_path, notifier):
    from fastapi.testclient import TestClient
    from app.main import create_app
    s = make_settings(tmp_path, test_phone="+573001111111, +573002222222")
    c = TestClient(create_app(s, notifier), follow_redirects=False)
    c.post("/login", data={"username": "docente", "password": "secreta"})
    assert "+57 3** *** 1111, +57 3** *** 2222" in c.get("/").text
    c.post(f"/arrive/{KEY}")
    assert sorted(t for t, _ in notifier.calls) == ["+573001111111", "+573002222222"]
    rows = sqlite3.connect(tmp_path / "t.db").execute(
        "select to_phone, intended_phone from notifications order by id").fetchall()
    assert rows == [("+573001111111", "+573001234567"), ("+573002222222", "+573001234567")]
    c.post(f"/arrive/{KEY}")
    assert len(notifier.calls) == 2
    with pytest.raises(ConfigError):
        make_settings(tmp_path, test_phone="+573001111111,123").validate()


def test_second_arrive_does_not_resend(auth, notifier):
    auth.post(f"/arrive/{KEY}")
    r = auth.post(f"/arrive/{KEY}")
    assert r.status_code == 200 and len(notifier.calls) == 1


def test_provider_failure_then_retry(auth, notifier, tmp_path):
    notifier.ok = False
    r = auth.post(f"/arrive/{KEY}")
    assert r.status_code == 200 and "Aviso no enviado" in r.text and "Reintentar" in r.text
    n = sqlite3.connect(tmp_path / "t.db").execute("select count(*) from attendance").fetchone()[0]
    assert n == 1
    notifier.ok = True
    r = auth.post(f"/arrive/{KEY}")
    assert "Aviso enviado" in r.text and len(notifier.calls) == 2
    n = sqlite3.connect(tmp_path / "t.db").execute("select count(*) from attendance").fetchone()[0]
    assert n == 1


def test_csv_has_no_phones(auth):
    auth.post(f"/arrive/{KEY}")
    r = auth.get("/report.csv?start=2000-01-01&end=2999-12-31")
    assert r.status_code == 200
    assert "fecha,hora,estudiante,grupo,estado_mensaje" in r.text
    assert "Ana Perez" in r.text and "enviado" in r.text
    assert "+57" not in r.text and "3001234567" not in r.text
    assert auth.get("/report.csv?start=x&end=y").status_code == 400


def test_mask():
    assert mask_phone("+573001234567") == "+57 3** *** 4567"


def test_startup_fails_without_test_phone(tmp_path):
    with pytest.raises(ConfigError):
        make_settings(tmp_path, test_phone="").validate()
    with pytest.raises(ConfigError):
        make_settings(tmp_path, password="").validate()
    with pytest.raises(ConfigError):
        make_settings(tmp_path, notifier="twilio").validate()


def test_from_env_fails_without_test_phone(monkeypatch):
    for k, v in dict(APP_USERNAME="u", APP_PASSWORD="p", SECRET_KEY="s", APP_MODE="test").items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("TEST_PHONE", raising=False)
    with pytest.raises(ConfigError):
        Settings.from_env()
