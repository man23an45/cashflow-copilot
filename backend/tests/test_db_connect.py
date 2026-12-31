import psycopg
import pytest

from app.storage import db


@pytest.mark.parametrize("fails, works", [(0, True), (1, True), (2, False)])
def test_a_stuck_connection_is_tried_once_more(monkeypatch, fails, works):
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://x")
    seen = []

    def connect(url, **how):
        seen.append(how["connect_timeout"])
        if len(seen) <= fails:
            raise psycopg.errors.ConnectionTimeout("timed out")
        return "conn"
    monkeypatch.setattr(psycopg, "connect", connect)
    if works:
        assert db._connect() == "conn"
    else:
        with pytest.raises(psycopg.OperationalError):
            db._connect()
    assert len(seen) == min(fails + 1, 2) and set(seen) == {5}


def test_a_wrong_password_is_not_tried_again(monkeypatch):
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://x")
    seen = []

    def connect(url, **how):
        seen.append(1)
        raise psycopg.OperationalError("password authentication failed")
    monkeypatch.setattr(psycopg, "connect", connect)
    with pytest.raises(psycopg.OperationalError):
        db._connect()
    assert len(seen) == 1
