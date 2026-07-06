"""Alembic environment — configured for our async engine and typed Settings.

CONCEPT: database-migrations-alembic. Alembic runs migrations either "online" (against
a live DB connection) or "offline" (emitting SQL). Because our engine is async, the
online path opens an async connection and runs the synchronous migration operations
inside `connection.run_sync(...)`.

`target_metadata` points at the ORM `Base.metadata`, which lets `alembic revision
--autogenerate` diff the models against the database to draft migrations. We still
review/hand-edit every generated script — autogenerate is a first draft, not gospel.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy.pool import NullPool

from portfoliopilot.adapters.db.orm import Base
from portfoliopilot.config import get_settings

config = context.config

# Inject the DB URL from our validated Settings (single source of truth).
config.set_main_option("sqlalchemy.url", get_settings().database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def do_run_migrations(connection: object) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)  # type: ignore[arg-type]
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Open an async connection and drive the (sync) migration ops through run_sync."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=NullPool,  # migrations are short-lived; no pool needed
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_offline() -> None:
    """Emit SQL without a live DB (useful for review/CI dry-runs)."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
