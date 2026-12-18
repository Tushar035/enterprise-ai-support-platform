"""add tenant safe ticket management

Revision ID: 59027d19fcda
Revises: 0db098f9ed55
Create Date: 2026-12-18 10:00:41.170741

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '59027d19fcda'
down_revision: Union[str, Sequence[str], None] = '0db098f9ed55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # Step 1: Add composite unique constraint to users.
    op.create_unique_constraint(
        'uq_users_tenant_id_id',
        'users',
        ['tenant_id', 'id']
    )

    # Step 2: Create tickets table.
    op.create_table(
        'tickets',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('tenant_id', sa.Uuid(), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('assigned_to', sa.Uuid(), nullable=True),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('priority', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),

        sa.ForeignKeyConstraint(
            ['tenant_id', 'assigned_to'],
            ['users.tenant_id', 'users.id'],
            name='fk_tickets_assigned_to_tenant'
        ),

        sa.ForeignKeyConstraint(
            ['tenant_id', 'created_by'],
            ['users.tenant_id', 'users.id'],
            name='fk_tickets_created_by_tenant'
        ),

        sa.ForeignKeyConstraint(
            ['tenant_id'],
            ['tenants.id']
        ),

        sa.PrimaryKeyConstraint('id')
    )

    # Step 3: Add tenant index.
    op.create_index(
        op.f('ix_tickets_tenant_id'),
        'tickets',
        ['tenant_id'],
        unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index(
        op.f('ix_tickets_tenant_id'),
        table_name='tickets'
    )

    op.drop_table('tickets')

    op.drop_constraint(
        'uq_users_tenant_id_id',
        'users',
        type_='unique'
    )
