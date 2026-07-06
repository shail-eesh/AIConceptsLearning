"""Postgres persistence adapter (SQLAlchemy 2.0, async).

The only place SQLAlchemy is imported. Translates between database rows (`orm.py`)
and pure domain models (`portfoliopilot.domain.models`). Implements the repository
ports declared in `portfoliopilot.domain.ports`.
"""
