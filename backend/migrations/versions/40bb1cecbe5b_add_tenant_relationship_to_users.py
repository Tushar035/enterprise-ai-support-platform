"""add tenant relationship to users

Revision ID: 40bb1cecbe5b
Revises: b54dd355dcf5
Create Date: 2026-12-17 15:26:40.031368

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '40bb1cecbe5b'
down_revision: Union[str, Sequence[str], None] = 'b54dd355dcf5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
    )

    op.create_index(
        "ix_users_tenant_id",
        "users",
        ["tenant_id"],
        unique=False,
    )

    op.create_foreign_key(
        "fk_users_tenant_id_tenants",
        "users",
        "tenants",
        ["tenant_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_users_tenant_id_tenants",
        "users",
        type_="foreignkey",
    )

    op.drop_index(
        "ix_users_tenant_id",
        table_name="users",
    )

    op.drop_column("users", "tenant_id")
