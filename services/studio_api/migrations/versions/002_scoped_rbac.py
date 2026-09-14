"""Persist scoped authorization and staged reviews without rewriting final decisions."""
from datetime import datetime, timezone
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "002_scoped_rbac"
down_revision = "609b44ae8517"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "role_assignments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column("scope_type", sa.String(30), nullable=False),
        sa.Column("scope_id", sa.String(36), nullable=False),
        sa.Column("agent_id", sa.String(36), sa.ForeignKey("agents.id")),
        sa.UniqueConstraint("subject", "role", "scope_type", "scope_id", name="uq_role_assignment"),
        sa.CheckConstraint("role IN ('SUPER_ADMIN','AGENT_OWNER','BUILDER','EVALUATOR','AUTHENTICATED_USER','AUDITOR')", name="ck_role_name"),
        sa.CheckConstraint("length(trim(subject)) > 0", name="ck_role_subject"),
        sa.CheckConstraint("(scope_type = 'platform' AND scope_id = '*' AND agent_id IS NULL) OR (scope_type = 'agent' AND agent_id IS NOT NULL AND scope_id = agent_id)", name="ck_role_scope"),
        sa.CheckConstraint("role != 'SUPER_ADMIN' OR scope_type = 'platform'", name="ck_super_admin_scope"),
    )
    op.create_index("ix_role_assignments_subject", "role_assignments", ["subject"])
    op.create_table(
        "authorization_bootstrap",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_bootstrap_singleton"),
    )
    op.create_table(
        "promotion_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_id", sa.String(36), sa.ForeignKey("promotion_requests.id"), nullable=False),
        sa.Column("stage", sa.String(30), nullable=False),
        sa.Column("actor", sa.String(200), nullable=False),
        sa.Column("outcome", sa.String(30), nullable=False),
        sa.Column("reason", sa.String, nullable=False),
        sa.CheckConstraint("stage IN ('EVALUATION','SECURITY','PLATFORM','COMPLIANCE')", name="ck_review_stage"),
        sa.CheckConstraint("outcome IN ('APPROVED','REJECTED','ABSTAINED')", name="ck_review_outcome"),
    )
    op.create_index("ix_promotion_reviews_request_id", "promotion_reviews", ["request_id"])
    op.add_column("promotion_requests", sa.Column("owner_identities", sa.JSON, nullable=False, server_default="[]"))
    op.add_column("audit_events", sa.Column("scope_type", sa.String(30), nullable=False, server_default="platform"))
    op.add_column("audit_events", sa.Column("scope_id", sa.String(36), nullable=False, server_default="*"))
    op.create_index("ix_audit_events_scope_id", "audit_events", ["scope_id"])

    # Preserve existing ownership and attribute historical events when the resource survives.
    db = op.get_bind()
    metadata = sa.MetaData()
    agents = sa.Table("agents", metadata, autoload_with=db)
    versions = sa.Table("agent_versions", metadata, autoload_with=db)
    requests = sa.Table("promotion_requests", metadata, autoload_with=db)
    events = sa.Table("audit_events", metadata, autoload_with=db)
    roles = sa.Table("role_assignments", metadata, autoload_with=db)
    timestamp = datetime.now(timezone.utc)
    owners = dict(db.execute(sa.select(agents.c.id, agents.c.owner)).all())
    resource_agents = {id: id for id in owners}
    version_agents = dict(db.execute(sa.select(versions.c.id, versions.c.agent_id)).all())
    resource_agents.update(version_agents)
    for request in db.execute(sa.select(requests)).mappings():
        agent_id = version_agents[request["version_id"]]
        resource_agents[request["id"]] = agent_id
        db.execute(requests.update().where(requests.c.id == request["id"]).values(owner_identities=[owners[agent_id]]))
    for event in db.execute(sa.select(events)).mappings().all():
        agent_id = resource_agents.get(event["entity_id"])
        if agent_id:
            db.execute(events.update().where(events.c.id == event["id"]).values(
                scope_type="agent", scope_id=agent_id,
                details={**event["details"], "scope_type": "agent", "scope_id": agent_id},
            ))
    for agent_id, owner in owners.items():
        id = str(uuid4())
        db.execute(roles.insert().values(id=id, created_at=timestamp, subject=owner, role="AGENT_OWNER", scope_type="agent", scope_id=agent_id, agent_id=agent_id))
        db.execute(events.insert().values(id=str(uuid4()), created_at=timestamp, actor="migration:002_scoped_rbac", action="role.granted", entity_id=id,
            scope_type="agent", scope_id=agent_id, details={"subject": owner, "role": "AGENT_OWNER", "scope_type": "agent", "scope_id": agent_id, "migration": True}))


def downgrade():
    op.drop_index("ix_audit_events_scope_id", table_name="audit_events")
    with op.batch_alter_table("audit_events") as batch:
        batch.drop_column("scope_id")
        batch.drop_column("scope_type")
    with op.batch_alter_table("promotion_requests") as batch:
        batch.drop_column("owner_identities")
    op.drop_table("promotion_reviews")
    op.drop_table("authorization_bootstrap")
    op.drop_table("role_assignments")
