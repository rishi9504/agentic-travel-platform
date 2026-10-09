"""Immutable environment binding and platform context."""
from alembic import op
import sqlalchemy as sa

revision = "0051_binding_context"
down_revision = "005_history"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('environment_binding_versions',
        sa.Column('agent_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('environment', sa.String(20), nullable=False, primary_key=False),
        sa.Column('dependency', sa.String(150), nullable=False, primary_key=False),
        sa.Column('number', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('document', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('digest', sa.String(64), nullable=False, primary_key=False),
        sa.Column('published_by', sa.String(200), nullable=False, primary_key=False),
        sa.Column('retired_at', sa.DateTime(timezone=True), nullable=True, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name='ck_environment_binding_versions_environment'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.UniqueConstraint('agent_id', 'environment', 'dependency', 'number'),
    )
    op.create_index('ix_environment_binding_versions_agent_id', 'environment_binding_versions', ['agent_id'], unique=False)
    op.create_table('binding_attestations',
        sa.Column('binding_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('kind', sa.String(30), nullable=False, primary_key=False),
        sa.Column('source_reference', sa.String(200), nullable=False, primary_key=False),
        sa.Column('evidence_digest', sa.String(71), nullable=False, primary_key=False),
        sa.Column('binding_digest', sa.String(64), nullable=False, primary_key=False),
        sa.Column('issued_by', sa.String(200), nullable=False, primary_key=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['binding_id'], ['environment_binding_versions.id']),
    )
    op.create_index('ix_binding_attestations_binding_id', 'binding_attestations', ['binding_id'], unique=False)
    op.create_table('binding_set_versions',
        sa.Column('agent_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('environment', sa.String(20), nullable=False, primary_key=False),
        sa.Column('name', sa.String(100), nullable=False, primary_key=False),
        sa.Column('number', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('binding_ids', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('required_capabilities', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('digest', sa.String(64), nullable=False, primary_key=False),
        sa.Column('published_by', sa.String(200), nullable=False, primary_key=False),
        sa.Column('retired_at', sa.DateTime(timezone=True), nullable=True, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name='ck_binding_set_versions_environment'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.UniqueConstraint('agent_id', 'environment', 'name', 'number'),
    )
    op.create_index('ix_binding_set_versions_agent_id', 'binding_set_versions', ['agent_id'], unique=False)
    op.create_table('platform_releases',
        sa.Column('component', sa.String(20), nullable=False, primary_key=False),
        sa.Column('artifact_digest', sa.String(71), nullable=False, primary_key=False),
        sa.Column('document', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('digest', sa.String(64), nullable=False, primary_key=False),
        sa.Column('published_by', sa.String(200), nullable=False, primary_key=False),
        sa.Column('retired_at', sa.DateTime(timezone=True), nullable=True, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.UniqueConstraint('component', 'artifact_digest'),
    )
    op.create_table('environment_selection_revisions',
        sa.Column('agent_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('environment', sa.String(20), nullable=False, primary_key=False),
        sa.Column('generation', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('binding_set_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('studio_release_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('runtime_release_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('enabled_capabilities', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('digest', sa.String(64), nullable=False, primary_key=False),
        sa.Column('selected_by', sa.String(200), nullable=False, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name='ck_environment_selection_revisions_environment'),
        sa.CheckConstraint('generation > 0', name='ck_environment_selection_revisions_generation'),
        sa.ForeignKeyConstraint(['studio_release_id'], ['platform_releases.id']),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['runtime_release_id'], ['platform_releases.id']),
        sa.ForeignKeyConstraint(['binding_set_id'], ['binding_set_versions.id']),
        sa.UniqueConstraint('agent_id', 'environment', 'generation'),
    )
    op.create_index('ix_environment_selection_revisions_agent_id', 'environment_selection_revisions', ['agent_id'], unique=False)
    op.create_table('environment_selections',
        sa.Column('agent_id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('environment', sa.String(20), nullable=False, primary_key=True),
        sa.Column('generation', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('revision_id', sa.String(36), nullable=False, primary_key=False),
        sa.CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name='ck_environment_selections_environment'),
        sa.CheckConstraint('generation > 0', name='ck_environment_selections_generation'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['revision_id'], ['environment_selection_revisions.id']),
    )
    op.create_table('binding_validations',
        sa.Column('version_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('revision_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('fingerprint', sa.String(64), nullable=False, primary_key=False),
        sa.Column('outcome', sa.String(20), nullable=False, primary_key=False),
        sa.Column('blockers', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('snapshot', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.Column('actor', sa.String(200), nullable=False, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['revision_id'], ['environment_selection_revisions.id']),
        sa.ForeignKeyConstraint(['version_id'], ['agent_versions.id']),
    )
    op.create_index('ix_binding_validations_version_id', 'binding_validations', ['version_id'], unique=False)
    op.create_table('certification_context_assertions',
        sa.Column('certificate_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('version_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('revision_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('validation_id', sa.String(36), nullable=False, primary_key=False),
        sa.Column('fingerprint', sa.String(64), nullable=False, primary_key=False),
        sa.Column('evidence', sa.JSON(), nullable=False, primary_key=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.Column('issued_by', sa.String(200), nullable=False, primary_key=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True, primary_key=False),
        sa.Column('id', sa.String(36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['version_id'], ['agent_versions.id']),
        sa.ForeignKeyConstraint(['validation_id'], ['binding_validations.id']),
        sa.ForeignKeyConstraint(['revision_id'], ['environment_selection_revisions.id']),
        sa.ForeignKeyConstraint(['certificate_id'], ['certification_records.id']),
    )
    op.create_index('ix_certification_context_assertions_certificate_id', 'certification_context_assertions', ['certificate_id'], unique=False)
    op.create_index('ix_certification_context_assertions_version_id', 'certification_context_assertions', ['version_id'], unique=False)
    if op.get_bind().dialect.name == "sqlite":
        # SQLite supports nullable inline REFERENCES with ALTER ADD COLUMN. Avoid
        # rebuilding a populated parent table while case/result FKs reference it.
        op.execute('ALTER TABLE evaluation_runs ADD COLUMN context_revision_id VARCHAR(36) REFERENCES environment_selection_revisions(id)')
        op.add_column("evaluation_runs", sa.Column("binding_context", sa.JSON(), nullable=True))
    else:
        op.add_column("evaluation_runs", sa.Column("context_revision_id", sa.String(36), nullable=True))
        op.add_column("evaluation_runs", sa.Column("binding_context", sa.JSON(), nullable=True))
        op.create_foreign_key("fk_evaluation_runs_context_revision_id", "evaluation_runs", "environment_selection_revisions", ["context_revision_id"], ["id"])


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        op.execute('ALTER TABLE evaluation_runs DROP COLUMN binding_context')
        op.execute('ALTER TABLE evaluation_runs DROP COLUMN context_revision_id')
    else:
        op.drop_constraint("fk_evaluation_runs_context_revision_id", "evaluation_runs", type_="foreignkey")
        op.drop_column("evaluation_runs", "binding_context")
        op.drop_column("evaluation_runs", "context_revision_id")
    op.drop_table('certification_context_assertions')
    op.drop_table('binding_validations')
    op.drop_table('environment_selections')
    op.drop_table('environment_selection_revisions')
    op.drop_table('platform_releases')
    op.drop_table('binding_set_versions')
    op.drop_table('binding_attestations')
    op.drop_table('environment_binding_versions')
