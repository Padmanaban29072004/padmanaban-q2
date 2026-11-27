import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

import app.models  # noqa: F401
from app.db.session import Base, engine


def _prepare_legacy_database(connection) -> None:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    if "users" not in tables or "alembic_version" in tables:
        return

    Base.metadata.create_all(connection)
    inspector = inspect(connection)
    document_columns = {column["name"] for column in inspector.get_columns("documents")}
    if "content_blob" not in document_columns:
        blob_type = "BYTEA" if connection.dialect.name == "postgresql" else "BLOB"
        connection.execute(text(f"ALTER TABLE documents ADD COLUMN content_blob {blob_type}"))

    confirmation_columns = {
        column["name"] for column in inspector.get_columns("tool_confirmations")
    }
    if "tool_call_id" not in confirmation_columns:
        connection.execute(
            text("ALTER TABLE tool_confirmations ADD COLUMN tool_call_id VARCHAR(100)")
        )
        connection.execute(
            text(
                "UPDATE tool_confirmations "
                "SET tool_call_id = 'legacy-' || CAST(id AS VARCHAR(100)) "
                "WHERE tool_call_id IS NULL"
            )
        )

    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS "
            "uq_conversations_agent_session_source "
            "ON conversations (agent_id, session_id, source)"
        )
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_tools_agent_tool "
            "ON agent_tools (agent_id, tool_id)"
        )
    )
    connection.execute(
        text(
            "CREATE TABLE IF NOT EXISTS alembic_version "
            "(version_num VARCHAR(32) NOT NULL)"
        )
    )
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    head = ScriptDirectory.from_config(config).get_current_head()
    connection.execute(text("INSERT INTO alembic_version (version_num) VALUES (:head)"), {"head": head})


async def main() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(_prepare_legacy_database)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
