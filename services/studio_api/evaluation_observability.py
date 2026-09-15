"""Secret-safe in-process evaluation metrics; replaceable by an exporter adapter."""
from collections import Counter
from threading import Lock


class EvaluationTelemetry:
    ALLOWED_LABELS = {"state", "category", "provider", "region", "model", "reason", "phase"}

    def __init__(self): self._counts, self._lock = Counter(), Lock()

    def increment(self, name, **labels):
        safe = tuple(sorted((key, str(value)) for key, value in labels.items() if key in self.ALLOWED_LABELS))
        with self._lock: self._counts[(name, safe)] += 1

    def snapshot(self):
        with self._lock:
            return [{"name": name, "labels": dict(labels), "value": value} for (name, labels), value in self._counts.items()]


telemetry = EvaluationTelemetry()
