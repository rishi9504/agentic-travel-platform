"""Durable local release intent and fenced reconciliation."""
from alembic import op
import sqlalchemy as sa

revision = "0052_release_foundation"
down_revision = "0051_binding_context"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('environment_releases',
        sa.Column('agent_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('version_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('environment', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('revision_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('approval_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('assertion_id', sa.String(length=36), nullable=True, primary_key=False),
        sa.Column('intent', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('digest', sa.String(length=64), nullable=False, primary_key=False),
        sa.Column('requested_by', sa.String(length=200), nullable=False, primary_key=False),
        sa.Column('deadline_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.Column('id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['assertion_id'], ['certification_context_assertions.id']),
        sa.ForeignKeyConstraint(['revision_id'], ['environment_selection_revisions.id']),
        sa.CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name='ck_release_environment'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['approval_id'], ['promotion_requests.id']),
        sa.ForeignKeyConstraint(['version_id'], ['agent_versions.id']),
    )
    op.create_index('ix_environment_releases_agent_id', 'environment_releases', ['agent_id'], unique=False)
    op.create_table('release_executions',
        sa.Column('release_id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('operation_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('phase', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('state', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('fence', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('attempts', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('lease_until', sa.DateTime(timezone=True), nullable=True, primary_key=False),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.Column('observed', sa.JSON(), nullable=False, primary_key=False),
        sa.UniqueConstraint('operation_id'),
        sa.ForeignKeyConstraint(['release_id'], ['environment_releases.id']),
        sa.CheckConstraint('fence >= 0 AND attempts >= 0', name='ck_release_execution_counters'),
    )
    op.create_table('release_events',
        sa.Column('release_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('kind', sa.String(length=40), nullable=False, primary_key=False),
        sa.Column('actor', sa.String(length=200), nullable=False, primary_key=False),
        sa.Column('details', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['release_id'], ['environment_releases.id']),
    )
    op.create_index('ix_release_events_release_id', 'release_events', ['release_id'], unique=False)
    op.create_table('release_smoke_evidence',
        sa.Column('release_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('fence', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('intent_digest', sa.String(length=64), nullable=False, primary_key=False),
        sa.Column('context_fingerprint', sa.String(length=64), nullable=False, primary_key=False),
        sa.Column('outcome', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('evidence', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['release_id'], ['environment_releases.id']),
        sa.UniqueConstraint('release_id', 'fence'),
    )
    op.create_index('ix_release_smoke_evidence_release_id', 'release_smoke_evidence', ['release_id'], unique=False)


def downgrade():
    op.drop_table('release_smoke_evidence')
    op.drop_table('release_events')
    op.drop_table('release_executions')
    op.drop_table('environment_releases')
