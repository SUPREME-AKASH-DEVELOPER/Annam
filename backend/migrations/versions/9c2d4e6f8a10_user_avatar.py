"""User avatar

Revision ID: 9c2d4e6f8a10
Revises: 7a1f3c9e2b40
Create Date: 2026-12-16 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c2d4e6f8a10"
down_revision: Union[str, Sequence[str], None] = "7a1f3c9e2b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar")
