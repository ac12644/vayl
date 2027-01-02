from pathlib import Path

import pytest

from vayl import doctor
from vayl.memory import llm_client, llm_memory


@pytest.fixture
def configured(monkeypatch, tmp_path):
    db = tmp_path / "existing.db"
    db.write_bytes(b"existing database contents")
    monkeypatch.setenv("VAYL_DB", str(db))
    monkeypatch.delenv("VAYL_DATABASE_URL", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MODEL", "test-chat")
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setenv("VAYL_ENCRYPT", "on")
    monkeypatch.setenv("VAYL_SLOT_SCHEMA", "preset:coding")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/fake/vayl-mcp")
    monkeypatch.setattr(llm_client, "_embed", lambda texts: [[0.1]])
    monkeypatch.setattr(llm_memory, "llm_extract_classify", lambda text, active: [])
    return db


def test_doctor_passes_without_changing_db(configured, capsys):
    before = configured.read_bytes()
    assert doctor.main([]) == 0
    out = capsys.readouterr().out
    assert "model=test-chat" in out
    assert "embedder=test-embed" in out
    assert "encryption=on" in out
    assert "PASS vayl-mcp" in out
    assert "PASS chat model" in out
    assert "PASS embedder" in out
    assert "PASS database" in out
    assert "PASS slot schema" in out
    assert configured.read_bytes() == before
    assert list(configured.parent.iterdir()) == [configured]


def test_doctor_does_not_create_missing_db(configured, monkeypatch, capsys):
    missing = configured.parent / "missing.db"
    monkeypatch.setenv("VAYL_DB", str(missing))
    assert doctor.main([]) == 0
    assert "will be created on first use" in capsys.readouterr().out
    assert not missing.exists()


def test_doctor_rejects_relative_db(configured, monkeypatch, capsys):
    monkeypatch.setenv("VAYL_DB", "relative.db")
    assert doctor.main([]) == 1
    assert "FAIL database" in capsys.readouterr().out
    assert not Path("relative.db").exists()


def test_doctor_reports_failure_and_hides_secrets(configured, monkeypatch, capsys):
    password = "distinctive-secret-password"
    key = "distinctive-api-key"
    monkeypatch.setenv("VAYL_DB", f"postgresql://user:{password}@localhost/db")
    monkeypatch.setenv("OPENAI_API_KEY", key)
    monkeypatch.setenv("OPENAI_MODEL", key)
    monkeypatch.setenv("VAYL_SLOT_SCHEMA", "preset:not-a-real-preset")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)

    def fail(*args):
        raise RuntimeError(f"server error with {password} and {key}")

    monkeypatch.setattr(doctor, "_db_check", fail)
    monkeypatch.setattr(llm_client, "_embed", fail)
    assert doctor.main([]) == 1
    out = capsys.readouterr().out
    assert "FAIL vayl-mcp" in out
    assert "FAIL embedder" in out
    assert "FAIL database" in out
    assert "FAIL slot schema" in out
    assert "model=(redacted)" in out
    assert password not in out and key not in out


def test_doctor_help_does_not_probe(monkeypatch, capsys):
    def fail(*args):
        raise AssertionError("must not probe")

    monkeypatch.setattr(doctor, "_db_check", fail)
    with pytest.raises(SystemExit) as exc:
        doctor.main(["--help"])
    assert exc.value.code == 0
    assert "vayl-doctor" in capsys.readouterr().out


def test_postgres_check_only_reads_permissions(monkeypatch):
    import sys
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    connect = MagicMock()
    conn = connect.return_value.__enter__.return_value
    conn.execute.return_value.fetchone.return_value = (True,)
    monkeypatch.setitem(sys.modules, "psycopg", SimpleNamespace(connect=connect))
    db = "postgresql://user:secret@localhost/db"
    assert "reachable" in doctor._db_check(db)
    connect.assert_called_once_with(db, connect_timeout=5)
    assert conn.execute.call_count == 1
    assert conn.execute.call_args.args[0].startswith("SELECT ")
    conn.execute.return_value.fetchone.return_value = (False,)
    with pytest.raises(doctor.DiagnosticFailure):
        doctor._db_check(db)


@pytest.mark.parametrize("kind, expected", [
    ("http", "HTTP 401, check your API key"),
    ("missing", "set ANTHROPIC_API_KEY"),
    ("offline", "start a local model"),
])
def test_doctor_actionable_model_errors(configured, monkeypatch, capsys, kind, expected):
    from urllib.error import HTTPError

    secret = "private-provider-secret"
    errors = {
        "http": HTTPError("https://example.invalid/" + secret, 401, secret, None, None),
        "missing": KeyError("ANTHROPIC_API_KEY"),
        "offline": llm_client.NoModel(secret),
    }
    def fail(*args):
        raise errors[kind]

    monkeypatch.setattr(llm_memory, "llm_extract_classify", fail)
    assert doctor.main([]) == 1
    out = capsys.readouterr().out
    assert expected in out
    assert secret not in out


def test_doctor_missing_db_parent(configured, monkeypatch, capsys):
    missing = configured.parent / "unknown-folder" / "new.db"
    monkeypatch.setenv("VAYL_DB", str(missing))
    assert doctor.main([]) == 0
    assert "will be created on first use" in capsys.readouterr().out
    assert not missing.parent.exists()


def test_doctor_missing_db_unwritable_parent(configured, monkeypatch):
    missing = configured.parent / "new.db"
    monkeypatch.setattr(doctor.os, "access", lambda *args: False)
    with pytest.raises(doctor.DiagnosticFailure, match="not writable"):
        doctor._db_check(str(missing))
    assert not missing.exists()


def test_doctor_rejects_directory_as_database(configured):
    with pytest.raises(doctor.DiagnosticFailure, match="not a file"):
        doctor._db_check(str(configured.parent))


def test_doctor_embedder_http_error_hides_details(configured, monkeypatch, capsys):
    from urllib.error import HTTPError

    def fail(*args):
        raise HTTPError("https://example.invalid/private-secret", 401, "private-secret", None, None)

    monkeypatch.setattr(llm_client, "_embed", fail)
    assert doctor.main([]) == 1
    out = capsys.readouterr().out
    assert "FAIL embedder: HTTP 401, check your API key" in out
    assert "private-secret" not in out


def test_doctor_names_a_bad_setting_but_not_its_value(configured, monkeypatch, capsys):
    monkeypatch.setenv("VAYL_ENCRYPT", "sk-pasted-in-the-wrong-place")
    monkeypatch.setenv("VAYL_SLOT_SCHEMA", "preset:codng")
    assert doctor.main([]) == 1
    out = capsys.readouterr().out
    assert "VAYL_ENCRYPT has an invalid value" in out and "sk-pasted" not in out
    assert "VAYL_SLOT_SCHEMA did not load" in out and "coding" in out


def test_doctor_checks_the_database_vayl_uses(configured, monkeypatch):
    seen = []
    monkeypatch.setenv("VAYL_DATABASE_URL", "postgresql://localhost/vayl")
    monkeypatch.setattr(doctor, "_db_check", lambda db: seen.append(db) or "ok")
    doctor.main([])
    assert seen == ["postgresql://localhost/vayl"]
