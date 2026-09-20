"""verify evaluation correctness closure"""
from alembic import op
import sqlalchemy as sa

revision = "0043_evaluation_closure"
down_revision = "0042_distributed_correctness"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evaluation_runs", sa.Column("max_concurrency", sa.Integer(), nullable=False, server_default="4"))
    connection = op.get_bind()
    runs = sa.table("evaluation_runs", sa.column("id"), sa.column("execution_policy", sa.JSON()),
                    sa.column("max_concurrency"))
    for row in connection.execute(sa.select(runs.c.id, runs.c.execution_policy)).mappings():
        policy = row["execution_policy"] or {}
        connection.execute(runs.update().where(runs.c.id == row["id"]).values(
            max_concurrency=int(policy.get("max_concurrency", 4))))


def downgrade():
    op.drop_column("evaluation_runs", "max_concurrency")
