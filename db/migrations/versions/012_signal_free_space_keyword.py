"""signal free space keyword

Revision ID: 012
Revises: 011
Create Date: 2026-12-22

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "012"
down_revision: Union[str, None] = "011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Filled after each signals collection for the main pains; the others stay NULL.
    op.add_column("signals", sa.Column("free_space_keyword", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("signals", "free_space_keyword")
