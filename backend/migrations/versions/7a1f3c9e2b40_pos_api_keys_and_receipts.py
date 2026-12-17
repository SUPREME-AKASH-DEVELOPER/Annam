"""POS API keys and receipts

Revision ID: 7a1f3c9e2b40
Revises: 5ce1c23436ec
Create Date: 2026-11-18 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7a1f3c9e2b40"
down_revision: Union[str, Sequence[str], None] = "5ce1c23436ec"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pos_api_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],
                                name=op.f("fk_pos_api_keys_organization_id_organizations"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"],
                                name=op.f("fk_pos_api_keys_created_by_user_id_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pos_api_keys")),
    )
    op.create_index(op.f("ix_pos_api_keys_organization_id"), "pos_api_keys",
                    ["organization_id"], unique=False)
    op.create_index(op.f("ix_pos_api_keys_prefix"), "pos_api_keys", ["prefix"], unique=True)

    op.create_table(
        "pos_receipts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("receipt_id", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],
                                name=op.f("fk_pos_receipts_organization_id_organizations"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pos_receipts")),
        sa.UniqueConstraint("organization_id", "receipt_id",
                            name="uq_pos_receipts_organization_id_receipt_id"),
    )
    op.create_index(op.f("ix_pos_receipts_organization_id"), "pos_receipts",
                    ["organization_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_pos_receipts_organization_id"), table_name="pos_receipts")
    op.drop_table("pos_receipts")
    op.drop_index(op.f("ix_pos_api_keys_prefix"), table_name="pos_api_keys")
    op.drop_index(op.f("ix_pos_api_keys_organization_id"), table_name="pos_api_keys")
    op.drop_table("pos_api_keys")
