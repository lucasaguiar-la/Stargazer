"""signal creation date

Revision ID: 010
Revises: 009
Create Date: 2026-12-16

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Filled by the next collection of each repository; there is nothing stored to
    # backfill it from.
    op.add_column("signals", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("signals", "created_at")
