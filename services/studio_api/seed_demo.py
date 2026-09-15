"""Explicit, idempotent local demo-role bootstrap. Run only after first-admin bootstrap."""
import argparse

from sqlalchemy import select

from . import authorization as auth, domain
from .database import session_factory
from .errors import DomainError
from .models import AuthorizationBootstrap, RoleAssignment


DEMO_ASSIGNMENTS = (
    ("builder", "AGENT_OWNER"),
    ("evaluator", "EVALUATOR"),
    ("auditor", "AUDITOR"),
    ("consumer", "AUTHENTICATED_USER"),
)


def seed_demo_roles(db, admin_subject):
    if db.get(AuthorizationBootstrap, 1) is None:
        raise DomainError("Seed the first Super Admin before local demo roles")
    actor = auth.Principal(admin_subject)
    auth.require(db, actor, "rbac.manage")
    created = []
    for subject, role in DEMO_ASSIGNMENTS:
        existing = db.scalar(select(RoleAssignment).where(
            RoleAssignment.subject == subject,
            RoleAssignment.role == role,
            RoleAssignment.scope_type == "platform",
            RoleAssignment.scope_id == "*",
        ))
        if existing is None:
            created.append(domain.grant_role(db, actor, subject, role))
    return created


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin-subject", default="reviewer")
    args = parser.parse_args()
    try:
        with session_factory().begin() as db:
            created = seed_demo_roles(db, args.admin_subject)
    except DomainError as exc:
        parser.exit(1, f"Demo bootstrap refused: {exc.message}\n")
    print(f"Local demo roles ready ({len(created)} new grants).")


if __name__ == "__main__":
    main()
