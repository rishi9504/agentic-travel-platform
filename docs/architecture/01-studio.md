# Studio bootstrap

The Studio control plane is a Python 3.12+ FastAPI service backed by PostgreSQL,
SQLAlchemy 2.x and Alembic. Routes validate HTTP inputs; `domain.py` owns promotion,
immutability, ownership and approval rules. Each request uses one database
transaction so a state change and its audit event commit or roll back together.

## Bootstrap decisions

- Agent metadata holds name, description and owner. Version `configuration` holds
  all behavior-defining data: prompts, model settings, tools, data bindings and
  routing metadata. Runtime configuration must never be stored in agent metadata.
- Version numbers are allocated under a parent-agent row lock. Submission and
  decisions lock the version, serializing concurrent promotion attempts.
- The explicit state sequence is DRAFT -> DEV_READY -> UAT_READY -> CERTIFIED ->
  STAGING -> PRODUCTION -> DEPRECATED. CERTIFIED is a manual admin attestation in
  this bootstrap; no evaluation engine is implemented.
- First submission permanently freezes configuration, even after rejection,
  cancellation or expiration. A new version is required for behavioral changes.
- Requests move from PENDING to one terminal workflow status; the version moves
  only on approval. A rejected attempt can be retried with a new request.
- A configured admin decides approvals, rejections and explicit expiration.
  Requesters may cancel their own pending requests. Production approval must be
  by an admin who is neither the agent owner nor the requester.
- Agent deletion archives the record. Only never-submitted versions can be
  deleted. Promotion decisions and audit events have no update/delete API.
- Lifecycle state represents promotion eligibility in this bootstrap. Publishing
  environment bindings and certified manifests belongs to the later registry work;
  approval here does not deploy an agent or invoke a runtime.

## Local identity boundary

`STUDIO_API_TOKENS` maps bearer tokens to server-configured names and roles.
Supported roles are `owner`, `admin` and `viewer`. All authenticated identities
can read; only owners of an agent and admins can edit it. This intentionally small
local adapter must be replaced with verified enterprise identity and scoped RBAC
before external deployment. No default tokens are enabled in the Python app.
Compose supplies clearly named local demonstration tokens on loopback ports.

Full builder scopes, evaluator roles, automated expiry, evaluation engines,
environment registries and runtime execution are outside prompt 001.
