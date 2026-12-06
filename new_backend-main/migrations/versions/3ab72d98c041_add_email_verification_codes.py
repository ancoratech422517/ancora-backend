"""Add short-lived email verification codes."""
from alembic import op
import sqlalchemy as sa


revision = "3ab72d98c041"
down_revision = "e4f5a6b7c8d9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "email_verification_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("code_digest", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "email",
            "purpose",
            name="uq_email_verification_email_purpose",
        ),
    )
    op.create_index(
        "ix_email_verification_expires_at",
        "email_verification_codes",
        ["expires_at"],
    )


def downgrade():
    op.drop_index(
        "ix_email_verification_expires_at",
        table_name="email_verification_codes",
    )
    op.drop_table("email_verification_codes")
