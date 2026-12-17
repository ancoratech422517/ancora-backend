"""Add persistent message reactions.

Revision ID: 2a7c9e4b1d60
Revises: 4d5e6f7a8b9c
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa


revision = "2a7c9e4b1d60"
down_revision = "4d5e6f7a8b9c"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "menssagem_reacoes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("mensagem_id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("emoji", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["mensagem_id"],
            ["menssagens.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "mensagem_id",
            "usuario_id",
            name="uq_reacoes_mensagem_usuario",
        ),
    )


def downgrade():
    op.drop_table("menssagem_reacoes")
