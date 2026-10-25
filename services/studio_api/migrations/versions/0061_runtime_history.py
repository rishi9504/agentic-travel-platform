"""Bound owner history and parent lookup without storing request text."""
from alembic import op
revision="0061_runtime_history"
down_revision="006_runtime_lifecycle"
branch_labels=None
depends_on=None

def upgrade():
    op.create_index("ix_runtime_owner_history","runtime_runs",["requested_by","created_at","id"])
    op.create_index("ix_runtime_parent","runtime_controls",["parent_id"])

def downgrade():
    op.drop_index("ix_runtime_parent",table_name="runtime_controls")
    op.drop_index("ix_runtime_owner_history",table_name="runtime_runs")
