"""agent run checkpoints (harness: resume after crash + replay view)

Revision ID: 0003_agent_runs
Revises: 0002_rag_kb
Create Date: 2026-07-08

CONCEPT: agent harness. One row per agent run, upserted on every checkpoint. The
transcript/trajectory JSONB is the resume payload AND the replay record (ADR-008 §1/§8).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0003_agent_runs"
down_revision: str | None = "0002_rag_kb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        # run_id is the natural key: checkpoints upsert, so one row tracks a run's latest state.
        sa.Column("run_id", sa.String(64), primary_key=True),
        sa.Column("agent", sa.String(40), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("termination_reason", sa.String(200), nullable=True),
        sa.Column("transcript", JSONB, nullable=False, server_default="[]"),
        sa.Column("trajectory", JSONB, nullable=False, server_default="[]"),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade() -> None:
    op.drop_table("agent_runs")
