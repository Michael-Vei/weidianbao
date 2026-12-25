import pytest


@pytest.fixture(autouse=True)
def isolated_session_database(monkeypatch, tmp_path):
    monkeypatch.setenv("WEIDIANBAO_DB_PATH", str(tmp_path / "sessions.sqlite3"))
