"""Append-only assessment supersession and invalidation observations."""
from alembic import op
import sqlalchemy as sa

revision = "005_history"
down_revision = "005_promotion_policy"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("policy_evaluation_events",
        sa.Column("id", sa.String(36), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("policy_evaluations.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("actor", sa.String(200), nullable=False),
        sa.Column("replacement_id", sa.String(36), sa.ForeignKey("policy_evaluations.id"), nullable=True),
        sa.UniqueConstraint("assessment_id", "kind"),
        sa.CheckConstraint("kind IN ('SUPERSEDED','INVALIDATED','EXPIRED')", name="ck_assessment_event_kind"))
    op.create_index("ix_policy_evaluation_events_assessment_id", "policy_evaluation_events", ["assessment_id"])


def downgrade():
    op.drop_index("ix_policy_evaluation_events_assessment_id", table_name="policy_evaluation_events")
    op.drop_table("policy_evaluation_events")
