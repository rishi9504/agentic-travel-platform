"""Restart-safe local simulated release reconciliation; no cloud deployment."""
import argparse
from .database import session_factory
from . import release_domain as release


class FakeReleaseAdapter:
    def execute(self, claim):
        return {**claim, "outcome": "PASS"}


class ReleaseWorker:
    def __init__(self, factory, adapter=None):
        self.factory, self.adapter = factory, adapter or FakeReleaseAdapter()

    def run_once(self):
        with self.factory.begin() as db:
            claim = release.claim(db)
        if not claim: return False
        if claim.get("terminal"): return True
        # No transaction or governance lock spans adapter work. Stable operation
        # identity is retained across retries; fence protects accepted observations.
        try: result = self.adapter.execute(claim)
        except Exception:
            result = {**claim, "outcome": "RETRY"}
        with self.factory.begin() as db:
            release.accept(db, result)
        return True

    def drain(self, max_steps=100):
        for _ in range(max_steps):
            if not self.run_once(): break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    worker = ReleaseWorker(session_factory())
    if args.once: worker.run_once()
    else: worker.drain()


if __name__ == "__main__": main()
