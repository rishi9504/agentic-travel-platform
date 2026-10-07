"""Versioned promotion policy, certification and hidden attempt accounting."""
from alembic import op
import sqlalchemy as sa

revision = "005_promotion_policy"
down_revision = "0043_evaluation_closure"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evaluation_runs", sa.Column("target_digest", sa.String(64), nullable=False, server_default=""))
    op.add_column("evaluation_runs", sa.Column("evidence_revision", sa.Integer(), nullable=False, server_default="0"))
    op.create_table('governance_lock',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
    )
    op.create_table('promotion_policies',
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('name'),
    )
    op.create_table('promotion_receipts',
        sa.Column('actor', sa.String(length=200), nullable=False),
        sa.Column('operation', sa.String(length=50), nullable=False),
        sa.Column('key', sa.String(length=200), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('result_id', sa.String(length=36), nullable=False),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('actor', 'operation', 'key'),
    )
    op.create_table('certification_limits',
        sa.Column('agent_id', sa.String(length=36), sa.ForeignKey('agents.id'), primary_key=True, nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('window_seconds', sa.Integer(), nullable=False),
        sa.CheckConstraint('attempts > 0 AND attempts <= 100 AND window_seconds >= 3600', name='ck_certification_limit'),
    )
    op.create_table('promotion_policy_versions',
        sa.Column('policy_id', sa.String(length=36), sa.ForeignKey('promotion_policies.id'), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('document', sa.JSON(), nullable=False),
        sa.Column('content_hash', sa.String(length=64), nullable=False),
        sa.Column('published_by', sa.String(length=200), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('policy_id', 'number'),
    )
    op.create_table('governed_risks',
        sa.Column('version_id', sa.String(length=36), sa.ForeignKey('agent_versions.id'), primary_key=True, nullable=False),
        sa.Column('risk', sa.String(length=20), nullable=False),
        sa.Column('target_digest', sa.String(length=64), nullable=False),
        sa.Column('approved_by', sa.String(length=200), nullable=False),
        sa.CheckConstraint("risk IN ('LOW','MEDIUM','HIGH')", name='ck_governed_risk'),
    )
    op.create_table('policy_activations',
        sa.Column('selector', sa.String(length=100), primary_key=True, nullable=False),
        sa.Column('policy_version_id', sa.String(length=36), sa.ForeignKey('promotion_policy_versions.id'), nullable=False),
    )
    op.create_table('certification_attempts',
        sa.Column('agent_id', sa.String(length=36), sa.ForeignKey('agents.id'), nullable=False),
        sa.Column('version_id', sa.String(length=36), sa.ForeignKey('agent_versions.id'), nullable=False),
        sa.Column('actor', sa.String(length=200), nullable=False),
        sa.Column('idempotency_key', sa.String(length=200), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('run_id', sa.String(length=36), sa.ForeignKey('evaluation_runs.id'), nullable=False),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('actor', 'idempotency_key'),
        sa.UniqueConstraint('run_id'),
    )
    op.create_index('ix_certification_attempt_agent_time', 'certification_attempts', ['agent_id', 'created_at'], unique=False)
    op.create_table('policy_evaluations',
        sa.Column('request_id', sa.String(length=36), sa.ForeignKey('promotion_requests.id'), nullable=False),
        sa.Column('policy_version_id', sa.String(length=36), sa.ForeignKey('promotion_policy_versions.id'), nullable=True),
        sa.Column('actor', sa.String(length=200), nullable=False),
        sa.Column('outcome', sa.String(length=20), nullable=False),
        sa.Column('target_digest', sa.String(length=64), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('evidence', sa.JSON(), nullable=False),
        sa.Column('gates', sa.JSON(), nullable=False),
        sa.Column('hidden', sa.Boolean(), nullable=False),
        sa.Column('valid_until', sa.DateTime(timezone=True), nullable=False),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("outcome IN ('PASS','FAIL','INCOMPLETE')", name='ck_policy_outcome'),
    )
    op.create_index('ix_policy_evaluation_request', 'policy_evaluations', ['request_id', 'created_at'], unique=False)
    op.create_table('promotion_bindings',
        sa.Column('request_id', sa.String(length=36), sa.ForeignKey('promotion_requests.id'), primary_key=True, nullable=False),
        sa.Column('policy_version_id', sa.String(length=36), sa.ForeignKey('promotion_policy_versions.id'), nullable=True),
        sa.Column('risk', sa.String(length=20), nullable=True),
    )
    op.create_table('certification_records',
        sa.Column('request_id', sa.String(length=36), sa.ForeignKey('promotion_requests.id'), nullable=False),
        sa.Column('version_id', sa.String(length=36), sa.ForeignKey('agent_versions.id'), nullable=False),
        sa.Column('assessment_id', sa.String(length=36), sa.ForeignKey('policy_evaluations.id'), nullable=False),
        sa.Column('issued_by', sa.String(length=200), nullable=False),
        sa.Column('target_digest', sa.String(length=64), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('scope', sa.JSON(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('request_id'),
    )
    op.create_index('ix_certification_records_version_id', 'certification_records', ['version_id'], unique=False)
    op.create_table('promotion_exceptions',
        sa.Column('assessment_id', sa.String(length=36), sa.ForeignKey('policy_evaluations.id'), nullable=False),
        sa.Column('request_id', sa.String(length=36), sa.ForeignKey('promotion_requests.id'), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('gate_ids', sa.JSON(), nullable=False),
        sa.Column('reason', sa.String(length=4000), nullable=False),
        sa.Column('issued_by', sa.String(length=200), nullable=False),
        sa.Column('approved_by', sa.String(length=200), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_promotion_exceptions_assessment_id', 'promotion_exceptions', ['assessment_id'], unique=False)
    op.create_index('ix_promotion_exceptions_request_id', 'promotion_exceptions', ['request_id'], unique=False)
    op.create_table('certification_events',
        sa.Column('certificate_id', sa.String(length=36), sa.ForeignKey('certification_records.id'), nullable=False),
        sa.Column('kind', sa.String(length=30), nullable=False),
        sa.Column('actor', sa.String(length=200), nullable=False),
        sa.Column('reason', sa.String(length=4000), nullable=False),
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_certification_events_certificate_id', 'certification_events', ['certificate_id'], unique=False)
    op.execute(sa.text("INSERT INTO governance_lock (id, revision) VALUES (1, 0)"))


def downgrade():
    op.drop_table('certification_events')
    op.drop_table('promotion_exceptions')
    op.drop_table('certification_records')
    op.drop_table('promotion_bindings')
    op.drop_table('policy_evaluations')
    op.drop_table('certification_attempts')
    op.drop_table('policy_activations')
    op.drop_table('governed_risks')
    op.drop_table('promotion_policy_versions')
    op.drop_table('certification_limits')
    op.drop_table('promotion_receipts')
    op.drop_table('promotion_policies')
    op.drop_table('governance_lock')
    op.drop_column("evaluation_runs", "evidence_revision")
    op.drop_column("evaluation_runs", "target_digest")
