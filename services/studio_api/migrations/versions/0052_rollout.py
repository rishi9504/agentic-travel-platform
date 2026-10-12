"""Rollout and descriptor activation history; preserve unverified legacy data."""
from alembic import op
import sqlalchemy as sa

revision = "0052_rollout"
down_revision = "0052_release_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('rollout_revisions',
        sa.Column('agent_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('environment', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('generation', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('primary_id', sa.String(length=36), nullable=True, primary_key=False),
        sa.Column('candidate_id', sa.String(length=36), nullable=True, primary_key=False),
        sa.Column('allocation', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('action', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('authorized_by', sa.String(length=200), nullable=False, primary_key=False),
        sa.Column('id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['candidate_id'], ['environment_releases.id']),
        sa.UniqueConstraint('agent_id', 'environment', 'generation'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['primary_id'], ['environment_releases.id']),
        sa.CheckConstraint('allocation IN (0,10,100) AND generation > 0', name='ck_rollout_allocation'),
    )
    op.create_index('ix_rollout_revisions_agent_id', 'rollout_revisions', ['agent_id'], unique=False)
    op.create_table('rollout_assignments',
        sa.Column('agent_id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('environment', sa.String(length=20), nullable=False, primary_key=True),
        sa.Column('generation', sa.Integer(), nullable=False, primary_key=False),
        sa.Column('revision_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['revision_id'], ['rollout_revisions.id']),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
    )
    op.create_table('registry_activations',
        sa.Column('release_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('rollout_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('entry_id', sa.String(length=36), nullable=False, primary_key=False),
        sa.Column('kind', sa.String(length=20), nullable=False, primary_key=False),
        sa.Column('id', sa.String(length=36), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, primary_key=False),
        sa.ForeignKeyConstraint(['entry_id'], ['capability_registry_entries.id']),
        sa.ForeignKeyConstraint(['rollout_id'], ['rollout_revisions.id']),
        sa.ForeignKeyConstraint(['release_id'], ['environment_releases.id']),
    )
    op.create_index('ix_registry_activations_release_id', 'registry_activations', ['release_id'], unique=False)
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE capability_registry_entries ADD COLUMN release_id VARCHAR(36) REFERENCES environment_releases(id)")
    else:
        op.add_column("capability_registry_entries", sa.Column("release_id", sa.String(36), nullable=True))
        op.create_foreign_key("fk_registry_release", "capability_registry_entries", "environment_releases", ["release_id"], ["id"])
    op.add_column("capability_registry_entries", sa.Column("verification", sa.String(30), nullable=False, server_default="LEGACY_UNVERIFIED"))


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE capability_registry_entries DROP COLUMN verification")
        op.execute("ALTER TABLE capability_registry_entries DROP COLUMN release_id")
    else:
        op.drop_constraint("fk_registry_release", "capability_registry_entries", type_="foreignkey")
        op.drop_column("capability_registry_entries", "verification")
        op.drop_column("capability_registry_entries", "release_id")
    op.drop_table('registry_activations')
    op.drop_table('rollout_assignments')
    op.drop_table('rollout_revisions')
