"""Deduplicate lesson views and enforce one view per lesson and user."""

from alembic import op
import sqlalchemy as sa


revision = "a6f2c1d8e9b0"
down_revision = "2a7c9e4b1d60"
branch_labels = None
depends_on = None

constraint_name = "uq_aula_video_visualizacao_usuario"
table_name = "aula_video_visualizacoes"


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return

    bind.execute(sa.text(
        f"DELETE FROM {table_name} "
        "WHERE id NOT IN ("
        "SELECT MIN(id) FROM "
        f"{table_name} GROUP BY aula_id, usuario_id"
        ")"
    ))

    constraints = {
        item["name"]
        for item in inspector.get_unique_constraints(table_name)
    }
    if constraint_name not in constraints:
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.create_unique_constraint(
                constraint_name,
                ["aula_id", "usuario_id"],
            )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return
    constraints = {
        item["name"]
        for item in inspector.get_unique_constraints(table_name)
    }
    if constraint_name in constraints:
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.drop_constraint(constraint_name, type_="unique")
