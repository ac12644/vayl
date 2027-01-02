"""Read-only setup diagnostics; importing the MCP server would create a store."""
import argparse
import logging
import os
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError, URLError

from vayl import __version__
from vayl.config import env_bool


class DiagnosticFailure(Exception):
    """A fixed, non-sensitive diagnostic message."""


def _db_check(db: str) -> str:
    from vayl.storage.db import _sqlite_path, detect_dialect

    if detect_dialect(db) == "postgres":
        import psycopg

        with psycopg.connect(db, connect_timeout=5) as conn:
            row = conn.execute(
                "SELECT current_setting('transaction_read_only') = 'off' "
                "AND has_schema_privilege(current_schema(), 'USAGE') "
                "AND has_schema_privilege(current_schema(), 'CREATE')"
            ).fetchone()
            if not row or not row[0]:
                raise DiagnosticFailure("PostgreSQL schema lacks required permissions")
        return "PostgreSQL reachable; schema permissions checked"
    path = Path(_sqlite_path(db)).expanduser()
    if not path.is_absolute():
        raise DiagnosticFailure("set VAYL_DB to an absolute path")
    folder = path.parent
    while not folder.exists():                   # Vayl creates missing folders on first use
        folder = folder.parent
    if not folder.is_dir() or not os.access(folder, os.W_OK):
        raise DiagnosticFailure("database directory is not writable")
    if not path.exists() and not path.is_symlink():
        return "will be created on first use"
    if not path.is_file():
        raise DiagnosticFailure("database path is not a file")
    # r+b cannot create a missing file; no bytes are written.
    with path.open("r+b"):
        pass
    return "absolute existing SQLite file; write access checked"


def _embed_check() -> str:
    from vayl.memory import llm_client

    with llm_client.single_attempt():
        llm_client._embed(["ping"])
    return "reachable"


def _chat_check() -> str:
    from vayl.memory import llm_client, llm_memory

    with llm_client.single_attempt():
        llm_memory.llm_extract_classify("health check", [])
    return "reachable"


def _schema_check() -> str:
    from vayl.memory.schema import list_presets, load

    if not os.environ.get("VAYL_SLOT_SCHEMA"):
        return "not configured (optional)"
    try:
        return f"loaded ({len(load())} slots)"
    except Exception as exc:
        raise DiagnosticFailure("VAYL_SLOT_SCHEMA did not load; use a valid JSON file or preset:NAME, "
                                f"where NAME is one of {', '.join(list_presets())}") from exc


def _path_check() -> str:
    if not shutil.which("vayl-mcp"):
        raise DiagnosticFailure("vayl-mcp not found on PATH")
    return "found on PATH"


def _safe_model(value: str) -> str:
    # Do not echo URLs, control characters or configured credentials as model names.
    secret_names = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "EMBED_API_KEY", "VAYL_KEY")
    if "://" in value or not value.isprintable() or any(
        os.environ.get(name) and os.environ[name] in value for name in secret_names
    ):
        return "(redacted)"
    return value


def _config_summary(db: str) -> str:
    from vayl.memory import llm_client
    from vayl.storage.db import detect_dialect

    provider = llm_client._provider()
    if provider == "openai":
        model = llm_client._openai_config()[2]
    elif provider == "groq":
        model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
    else:
        model = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
    embedder = llm_client._embed_config()[2]
    encrypted = "on" if env_bool("VAYL_ENCRYPT", True) else "off"
    # A database URL may contain a password or sensitive query parameters.
    return (f"model={_safe_model(model)}, embedder={_safe_model(embedder)}, "
            f"db={detect_dialect(db)} (location hidden), encryption={encrypted}")


def _model_failure(exc: Exception) -> str:
    from vayl.memory.llm_client import NoModel

    if isinstance(exc, HTTPError):
        if exc.code in (401, 403):
            return f"HTTP {exc.code}, check your API key (set it if missing)"
        if exc.code == 404:
            return "HTTP 404, check the configured model and endpoint"
        if exc.code == 429:
            return "HTTP 429, check rate limits or quota"
        return f"HTTP {exc.code}, check the model server"
    if isinstance(exc, KeyError) and exc.args and exc.args[0] in (
        "ANTHROPIC_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "EMBED_API_KEY"
    ):
        return f"missing API key; set {exc.args[0]}"
    if isinstance(exc, NoModel):
        return "no model is running; start a local model such as Ollama or configure an API key"
    if isinstance(exc, (URLError, TimeoutError)):
        return "model unavailable; check the endpoint and server"
    return _setting_failure(exc)


def _setting_failure(exc: Exception) -> str:
    """Name the setting, never its value: a key pasted into the wrong variable must not be printed."""
    if not isinstance(exc, ValueError):
        return type(exc).__name__
    name = re.match(r"[A-Z][A-Z0-9_]+(?= must be )", str(exc))
    return f"{name[0]} has an invalid value" if name else "invalid setting; see the other checks"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vayl-doctor", description="Check Vayl setup without creating a database.")
    parser.add_argument("--version", action="version", version=f"vayl-doctor {__version__}")
    parser.parse_args(argv)
    db = os.environ.get("VAYL_DATABASE_URL") or os.environ.get("VAYL_DB", "vayl.db")
    checks: list[tuple[str, Callable[[], str]]] = [
        ("config", lambda: _config_summary(db)),
        ("vayl-mcp", _path_check),
        ("chat model", _chat_check),
        ("embedder", _embed_check),
        ("database", lambda: _db_check(db)),
        ("slot schema", _schema_check),
    ]
    failed = False
    previous_level = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        for name, check in checks:
            try:
                print(f"PASS {name}: {check()}")
            except DiagnosticFailure as exc:
                print(f"FAIL {name}: {exc}")
                failed = True
            except Exception as exc:
                # Raw provider/database errors can include credentials.
                detail = _model_failure(exc) if name in ("chat model", "embedder") else _setting_failure(exc)
                print(f"FAIL {name}: {detail}")
                failed = True
    finally:
        logging.disable(previous_level)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
