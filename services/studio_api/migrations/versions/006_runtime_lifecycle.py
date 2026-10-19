"""Canonical receipts, persisted routing seeds, bounded recovery and retention."""
from alembic import op
import sqlalchemy as sa
revision="006_runtime_lifecycle"
down_revision="006_runtime"
branch_labels=None
depends_on=None

def upgrade():
    # Older checkpoint runs had no receipt/deadline; preserve history without replay.
    op.execute("UPDATE runtime_runs SET status='INTERRUPTED' WHERE status='RUNNING'")
    op.create_table("runtime_controls",sa.Column("run_id",sa.String(36),sa.ForeignKey("runtime_runs.id"),primary_key=True),
        sa.Column("actor",sa.String(200),nullable=False),sa.Column("operation",sa.String(30),nullable=False),
        sa.Column("key",sa.String(200),nullable=False),sa.Column("body_hash",sa.String(64),nullable=False),
        sa.Column("seed",sa.String(36),nullable=False),sa.Column("deadline_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),sa.Column("parent_id",sa.String(36),nullable=True),
        sa.Column("result",sa.JSON(),nullable=False),sa.UniqueConstraint("actor","operation","key"))

def downgrade():op.drop_table("runtime_controls")
