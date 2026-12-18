
"""Add 2 ticket comments and audit logs."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Alembic revision identifiers
revision: str = "3952f12012d4"
down_revision: Union[str, Sequence[str], None] = "59027d19fcda"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # STEP 1: Add composite unique constraint to tickets.
    # Required by the composite foreign keys below.

    op.create_unique_constraint(
        "uq_tickets_tenant_id_id",
        "tickets",
        ["tenant_id", "id"],
    )

    # STEP 2: Create ticket audit logs.

    op.create_table(
        "ticket_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_ticket_audit_actor_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ticket_id"],
            ["tickets.tenant_id", "tickets.id"],
            name="fk_ticket_audit_ticket_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_ticket_audit_logs_tenant_id",
        "ticket_audit_logs",
        ["tenant_id"],
        unique=False,
    )

    # STEP 3: Create ticket comments.

    op.create_table(
        "ticket_comments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ticket_id"],
            ["tickets.tenant_id", "tickets.id"],
            name="fk_ticket_comments_ticket_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_ticket_comments_user_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_ticket_comments_tenant_id",
        "ticket_comments",
        ["tenant_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""

    # Drop comments first.

    op.drop_index(
        "ix_ticket_comments_tenant_id",
        table_name="ticket_comments",
    )
    op.drop_table("ticket_comments")

    # Drop audit logs.

    op.drop_index(
        "ix_ticket_audit_logs_tenant_id",
        table_name="ticket_audit_logs",
    )
    op.drop_table("ticket_audit_logs")

    # Drop composite unique constraint last.

    op.drop_constraint(
        "uq_tickets_tenant_id_id",
        "tickets",
        type_="unique",
    )
