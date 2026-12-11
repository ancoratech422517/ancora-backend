"""Store product names without a fixed character limit."""

from alembic import op
import sqlalchemy as sa


revision = "4d5e6f7a8b9c"
down_revision = "3ab72d98c041"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.alter_column(
        "Produto_usuario",
        "nome_produto",
        existing_type=sa.String(length=100),
        type_=sa.Text(),
        existing_nullable=False,
    )
    op.alter_column(
        "Pedidos_produtos",
        "nome_produto",
        existing_type=sa.String(length=100),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.alter_column(
        "Pedidos_produtos",
        "nome_produto",
        existing_type=sa.Text(),
        type_=sa.String(length=100),
        existing_nullable=False,
    )
    op.alter_column(
        "Produto_usuario",
        "nome_produto",
        existing_type=sa.Text(),
        type_=sa.String(length=100),
        existing_nullable=False,
    )
