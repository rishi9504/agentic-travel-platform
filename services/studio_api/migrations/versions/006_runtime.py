"""Structured runtime outcomes and node observations."""
from alembic import op
import sqlalchemy as sa
revision = "006_runtime"
down_revision = "0052_rollout"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("runtime_runs", sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("requested_by",sa.String(200),nullable=False), sa.Column("environment",sa.String(20),nullable=False),
        sa.Column("status",sa.String(30),nullable=False),sa.Column("outcome",sa.JSON(),nullable=False))
    op.create_table("runtime_traces",sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("run_id",sa.String(36),sa.ForeignKey("runtime_runs.id"),nullable=False),
        sa.Column("node",sa.String(40),nullable=False),sa.Column("status",sa.String(20),nullable=False),
        sa.Column("elapsed_ms",sa.Integer(),nullable=False),sa.Column("code",sa.String(80),nullable=True))
    op.create_index("ix_runtime_traces_run_id","runtime_traces",["run_id"])

def downgrade():
    op.drop_table("runtime_traces")
    op.drop_table("runtime_runs")
