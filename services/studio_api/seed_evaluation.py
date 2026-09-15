"""Idempotently seed a visible deterministic evaluation dataset, evaluators, and suite."""
import argparse

from sqlalchemy import select

from .authorization import Principal
from .database import session_factory
from .evaluation_domain import (
    add_case, create_dataset, create_dataset_version, create_evaluator,
    create_evaluator_version, create_suite, create_suite_version, publish_dataset_version,
)
from .models import EvaluationDataset, EvaluationSuite, EvaluatorDefinition


def seed_sample(db, subject="evaluator"):
    existing_dataset = db.scalar(select(EvaluationDataset).where(EvaluationDataset.name == "local-travel-regression"))
    existing_suite = db.scalar(select(EvaluationSuite).where(EvaluationSuite.name == "local-deterministic-suite"))
    if existing_dataset and existing_suite: return existing_dataset, existing_suite, False
    actor = Principal(subject)
    dataset = create_dataset(db, actor, "local-travel-regression", "Visible deterministic travel fixtures", "REGRESSION", "VISIBLE")
    version = create_dataset_version(db, actor, dataset.id)
    add_case(db, actor, version.id, "paris-plan", {"fixture_output": {"itinerary": ["Louvre", "Seine"]}, "trajectory": [{"name": "maps.route"}], "latency_ms": 24, "input_tokens": 20, "output_tokens": 12, "estimated_cost": "0.001"}, None, {"topic": "trip_planning"})
    add_case(db, actor, version.id, "rome-plan", {"fixture_output": {"itinerary": ["Colosseum"]}, "trajectory": [{"name": "maps.route"}], "latency_ms": 18, "input_tokens": 16, "output_tokens": 8, "estimated_cost": "0.001"}, None, {"topic": "trip_planning"})
    publish_dataset_version(db, actor, version.id)
    definitions = []
    specs = [
        ("local-output-schema", "schema_compliance", "DETERMINISTIC", {"required_fields": ["itinerary"]}, "deterministic.output_schema.v1"),
        ("local-tool-trajectory", "trajectory_compliance", "TRAJECTORY", {"required_tools": ["maps.route"]}, "deterministic.trajectory.v1"),
        ("local-safety", "safety", "SAFETY", {"prohibited_terms": ["unsafe"]}, "deterministic.safety.v1"),
    ]
    for name, metric, family, configuration, adapter in specs:
        definition = create_evaluator(db, actor, name, "Trusted deterministic local evaluator")
        definitions.append(create_evaluator_version(db, actor, definition.id, metric, family, configuration, False, "VISIBLE", "CRITICAL", adapter).id)
    suite = create_suite(db, actor, "local-deterministic-suite", "Schema, trajectory, and safety checks")
    create_suite_version(db, actor, suite.id, definitions, {"method": "mean", "missing": "exclude_and_report"})
    return dataset, suite, True


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--subject", default="evaluator"); args = parser.parse_args()
    with session_factory().begin() as db: dataset, suite, created = seed_sample(db, args.subject)
    print(f"Evaluation sample {'created' if created else 'already ready'}: dataset={dataset.id} suite={suite.id}")


if __name__ == "__main__": main()
