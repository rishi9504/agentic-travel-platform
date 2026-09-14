"""Explicit, one-shot local bootstrap. Never executed by API startup or token auth."""
import argparse

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .authorization import Principal
from .database import session_factory
from .domain import audit
from .errors import DomainError
from .models import AuthorizationBootstrap, RoleAssignment


def seed_admin(db, subject):
    if not subject.strip() or len(subject) > 200:
        raise DomainError("A nonempty identity of at most 200 characters is required", 422)
    if db.get(AuthorizationBootstrap, 1) or db.scalar(select(RoleAssignment.id).where(RoleAssignment.role == "SUPER_ADMIN")):
        raise DomainError("Authorization is already bootstrapped; use an existing administrator")
    # Singleton insertion arbitrates concurrent seed attempts in the database.
    db.add(AuthorizationBootstrap(id=1, subject=subject))
    db.flush()
    assignment = RoleAssignment(subject=subject, role="SUPER_ADMIN", scope_type="platform", scope_id="*")
    db.add(assignment)
    audit(db, Principal(subject), "role.granted", assignment, subject=subject, role="SUPER_ADMIN", bootstrap=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    args = parser.parse_args()
    try:
        with session_factory().begin() as db:
            seed_admin(db, args.subject)
    except (DomainError, IntegrityError) as exc:
        parser.exit(1, f"Bootstrap refused: {getattr(exc, 'message', 'concurrent bootstrap attempt')}\n")
    print(f"Seeded first SUPER_ADMIN: {args.subject}")


if __name__ == "__main__":
    main()
