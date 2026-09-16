"""close evaluation distributed correctness gaps"""
from alembic import op
import sqlalchemy as sa
from decimal import Decimal

revision = "0042_distributed_correctness"
down_revision = "0041_exact_quality_cost"
branch_labels = None
depends_on = None


def upgrade():
    for name, column in (
        ("materialization_token", sa.Column("materialization_token", sa.String(200), nullable=True)),
        ("materialization_owner", sa.Column("materialization_owner", sa.String(200), nullable=True)),
        ("materialization_fence", sa.Column("materialization_fence", sa.Integer(), nullable=False, server_default="0")),
        ("materialization_lease_expires_at", sa.Column("materialization_lease_expires_at", sa.DateTime(timezone=True), nullable=True)),
        ("cancelled_cases", sa.Column("cancelled_cases", sa.Integer(), nullable=False, server_default="0")),
        ("input_tokens", sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0")),
        ("output_tokens", sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0")),
        ("model_calls", sa.Column("model_calls", sa.Integer(), nullable=False, server_default="0")),
        ("tool_calls", sa.Column("tool_calls", sa.Integer(), nullable=False, server_default="0")),
        ("estimated_cost", sa.Column("estimated_cost", sa.Numeric(20, 8), nullable=False, server_default="0")),
        ("last_dispatched_at", sa.Column("last_dispatched_at", sa.DateTime(timezone=True), nullable=True)),
        ("next_reconcile_at", sa.Column("next_reconcile_at", sa.DateTime(timezone=True), nullable=True)),
        ("last_reconciled_at", sa.Column("last_reconciled_at", sa.DateTime(timezone=True), nullable=True)),
    ):
        op.add_column("evaluation_runs", column)
    op.create_index("ix_evaluation_runs_last_dispatched_at", "evaluation_runs", ["last_dispatched_at"])
    op.create_index("ix_evaluation_runs_next_reconcile_at", "evaluation_runs", ["next_reconcile_at"])
    op.create_index("ix_evaluation_runs_scheduler", "evaluation_runs", ["state", "last_dispatched_at", "created_at"])

    for name, column in (
        ("accounting_applied", sa.Column("accounting_applied", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("latency_ms", sa.Column("latency_ms", sa.Float(), nullable=True)),
        ("input_tokens", sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0")),
        ("output_tokens", sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0")),
        ("model_calls", sa.Column("model_calls", sa.Integer(), nullable=False, server_default="0")),
        ("tool_calls", sa.Column("tool_calls", sa.Integer(), nullable=False, server_default="0")),
        ("estimated_cost", sa.Column("estimated_cost", sa.Numeric(20, 8), nullable=False, server_default="0")),
        ("currency", sa.Column("currency", sa.String(30), nullable=True)),
    ):
        op.add_column("case_executions", column)
    op.create_index("ix_case_executions_claim", "case_executions", ["run_id", "state", "not_before", "ordinal"])
    op.create_index("ix_case_executions_repair", "case_executions", ["run_id", "state", "lease_expires_at"])

    connection = op.get_bind()
    cases = sa.table("case_executions", sa.column("id"), sa.column("run_id"), sa.column("state"),
                     sa.column("execution_snapshot", sa.JSON()), sa.column("accounting_applied"),
                     sa.column("latency_ms"), sa.column("input_tokens"), sa.column("output_tokens"),
                     sa.column("model_calls"), sa.column("tool_calls"), sa.column("estimated_cost"),
                     sa.column("currency"))
    runs = sa.table("evaluation_runs", sa.column("id"), sa.column("completed_cases"),
                    sa.column("failed_cases"), sa.column("cancelled_cases"), sa.column("input_tokens"),
                    sa.column("output_tokens"), sa.column("model_calls"), sa.column("tool_calls"),
                    sa.column("estimated_cost"))
    totals = {}
    for row in connection.execute(sa.select(cases.c.id, cases.c.run_id, cases.c.state,
                                             cases.c.execution_snapshot)).mappings():
        if row["state"] not in {"COMPLETED", "TERMINAL_FAILURE", "CANCELLED"}: continue
        snapshot = row["execution_snapshot"] or {}
        values = {"accounting_applied": True}
        for field in ("latency_ms", "input_tokens", "output_tokens", "model_calls", "tool_calls", "currency"):
            if field in snapshot: values[field] = snapshot[field]
        if "estimated_cost" in snapshot: values["estimated_cost"] = Decimal(str(snapshot["estimated_cost"]))
        connection.execute(cases.update().where(cases.c.id == row["id"]).values(**values))
        total = totals.setdefault(row["run_id"], {"completed_cases": 0, "failed_cases": 0, "cancelled_cases": 0,
            "input_tokens": 0, "output_tokens": 0, "model_calls": 0, "tool_calls": 0, "estimated_cost": Decimal("0")})
        total[{"COMPLETED": "completed_cases", "TERMINAL_FAILURE": "failed_cases", "CANCELLED": "cancelled_cases"}[row["state"]]] += 1
        for field in ("input_tokens", "output_tokens", "model_calls", "tool_calls"):
            total[field] += int(snapshot.get(field, 0))
        total["estimated_cost"] += Decimal(str(snapshot.get("estimated_cost", "0")))
    for run_id, values in totals.items():
        connection.execute(runs.update().where(runs.c.id == run_id).values(**values))


def downgrade():
    op.drop_index("ix_case_executions_repair", table_name="case_executions")
    op.drop_index("ix_case_executions_claim", table_name="case_executions")
    for name in ("currency", "estimated_cost", "tool_calls", "model_calls", "output_tokens", "input_tokens", "latency_ms", "accounting_applied"):
        op.drop_column("case_executions", name)
    op.drop_index("ix_evaluation_runs_scheduler", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_next_reconcile_at", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_last_dispatched_at", table_name="evaluation_runs")
    for name in ("last_reconciled_at", "next_reconcile_at", "last_dispatched_at", "estimated_cost", "tool_calls", "model_calls", "output_tokens", "input_tokens", "cancelled_cases", "materialization_lease_expires_at", "materialization_fence", "materialization_owner", "materialization_token"):
        op.drop_column("evaluation_runs", name)
