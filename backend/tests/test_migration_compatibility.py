import os
import sqlite3
import subprocess
import sys
from pathlib import Path


BACKEND_ROOT = Path(__file__).parents[1]


def _run_alembic(database_url: str, revision: str) -> None:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision],
        cwd=BACKEND_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )


def _run_bootstrap(database_url: str) -> None:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    subprocess.run(
        [sys.executable, "scripts/bootstrap_db.py"],
        cwd=BACKEND_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )


def test_legacy_confirmation_rows_are_backfilled(tmp_path):
    database_path = tmp_path / "legacy.db"
    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"
    _run_alembic(database_url, "2dfb4ca15555")

    connection = sqlite3.connect(database_path)
    connection.execute(
        """
        INSERT INTO tool_confirmations (
            id, agent_id, conversation_id, session_id, source, tool_name,
            arguments_json, created_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        (
            "legacy-confirmation",
            1,
            1,
            "legacy-session",
            "playground",
            "create_reminder",
            "{}",
        ),
    )
    connection.commit()
    connection.close()

    _run_alembic(database_url, "head")

    connection = sqlite3.connect(database_path)
    tool_call_id = connection.execute(
        "SELECT tool_call_id FROM tool_confirmations WHERE id = ?",
        ("legacy-confirmation",),
    ).fetchone()[0]
    connection.close()
    assert tool_call_id == "legacy-legacy-confirmation"


def test_bootstrap_repairs_pre_alembic_schema(tmp_path):
    database_path = tmp_path / "pre-alembic.db"
    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY);
        CREATE TABLE documents (
            id INTEGER PRIMARY KEY,
            agent_id INTEGER NOT NULL,
            filename VARCHAR(512) NOT NULL,
            content_type VARCHAR(100) NOT NULL,
            file_path VARCHAR(1024) NOT NULL,
            status VARCHAR(50) NOT NULL,
            error_message TEXT,
            created_at DATETIME NOT NULL
        );
        CREATE TABLE tool_confirmations (
            id VARCHAR(36) PRIMARY KEY,
            user_id INTEGER,
            agent_id INTEGER NOT NULL,
            conversation_id INTEGER NOT NULL,
            session_id VARCHAR(100) NOT NULL,
            source VARCHAR(50) NOT NULL,
            tool_name VARCHAR(100) NOT NULL,
            arguments_json TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            consumed_at DATETIME
        );
        """
    )
    connection.execute(
        """
        INSERT INTO tool_confirmations (
            id, agent_id, conversation_id, session_id, source, tool_name,
            arguments_json, created_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        (
            "bootstrap-confirmation",
            1,
            1,
            "legacy-session",
            "playground",
            "create_reminder",
            "{}",
        ),
    )
    connection.commit()
    connection.close()

    _run_bootstrap(database_url)
    _run_alembic(database_url, "head")

    connection = sqlite3.connect(database_path)
    document_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(documents)")
    }
    confirmation_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(tool_confirmations)")
    }
    tool_call_id = connection.execute(
        "SELECT tool_call_id FROM tool_confirmations WHERE id = ?",
        ("bootstrap-confirmation",),
    ).fetchone()[0]
    connection.close()

    assert "content_blob" in document_columns
    assert "tool_call_id" in confirmation_columns
    assert tool_call_id == "legacy-bootstrap-confirmation"
