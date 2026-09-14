"""Add validated manifest storage and an environment-scoped capability registry."""
from alembic import op
import sqlalchemy as sa

revision = "003_manifest_registry"
down_revision = "002_scoped_rbac"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_versions", sa.Column("content_format", sa.String(30), nullable=False, server_default="LEGACY_CONFIGURATION"))
    if op.get_bind().dialect.name != "sqlite":
        op.create_check_constraint("ck_version_content_format", "agent_versions", "content_format IN ('LEGACY_CONFIGURATION','AGENT_MANIFEST')")
    op.create_table(
        "agent_manifests",
        sa.Column("version_id", sa.String(36), sa.ForeignKey("agent_versions.id"), primary_key=True),
        sa.Column("manifest_schema_version", sa.Integer(), nullable=False),
        sa.Column("document", sa.JSON(), nullable=False),
    )
    op.create_table(
        "capability_registry_entries",
        sa.Column("environment", sa.String(20), nullable=False),
        sa.Column("capability_key", sa.String(100), nullable=False),
        sa.Column("provider_type", sa.String(30), nullable=False),
        sa.Column("provider_id", sa.String(36), nullable=False),
        sa.Column("provider_version", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.String(36), nullable=False),
        sa.Column("input_schema_ref", sa.String(250), nullable=False),
        sa.Column("output_schema_ref", sa.String(250), nullable=False),
        sa.Column("routing_metadata", sa.JSON(), nullable=False),
        sa.Column("quality_metadata", sa.JSON(), nullable=False),
        sa.Column("health_metadata", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("active_slot", sa.String(10), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_by_id", sa.String(36), nullable=True),
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("environment IN ('DEV','UAT','STAGING','PROD')", name="ck_registry_environment"),
        sa.CheckConstraint("provider_type IN ('agent','tool','workflow')", name="ck_registry_provider_type"),
        sa.CheckConstraint("status IN ('ACTIVE','SUPERSEDED','UNPUBLISHED','DEPRECATED')", name="ck_registry_status"),
        sa.CheckConstraint("(status = 'ACTIVE' AND active_slot = 'ACTIVE') OR (status != 'ACTIVE' AND active_slot IS NULL)", name="ck_registry_active_slot"),
        sa.ForeignKeyConstraint(["version_id"], ["agent_versions.id"]),
        sa.ForeignKeyConstraint(["superseded_by_id"], ["capability_registry_entries.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("environment", "capability_key", "active_slot", name="uq_active_registry_capability"),
        sa.UniqueConstraint("environment", "capability_key", "version_id", name="uq_registry_publication"),
    )
    op.create_index("ix_capability_registry_entries_environment", "capability_registry_entries", ["environment"])
    op.create_index("ix_capability_registry_entries_capability_key", "capability_registry_entries", ["capability_key"])
    op.create_index("ix_capability_registry_entries_provider_id", "capability_registry_entries", ["provider_id"])
    op.create_index("ix_capability_registry_entries_version_id", "capability_registry_entries", ["version_id"])


def downgrade():
    op.drop_table("capability_registry_entries")
    op.drop_table("agent_manifests")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("ck_version_content_format", "agent_versions", type_="check")
    op.drop_column("agent_versions", "content_format")
