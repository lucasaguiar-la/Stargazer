"""signal labeled at

Revision ID: 013
Revises: 012
Create Date: 2026-12-27

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "013"
down_revision: Union[str, None] = "012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Set when a model labels the signal's themes; the rows already stored stay NULL (unlabelled).
    op.add_column("signals", sa.Column("labeled_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("signals", "labeled_at")
