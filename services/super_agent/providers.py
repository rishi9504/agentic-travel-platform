"""Deterministic local providers. Replace through server-side dependency injection."""
from .contracts import Classification, Plan, Step, Observation

class FakeClassifier:
    def classify(self, context):
        query = context.request.query.casefold()
        if any(word in query for word in ["book", "pay", "ticket"]):
            return Classification(intent="HUMAN")
        if any(word in query for word in ["hello", "help", "thank"]):
            return Classification(intent="GENERAL")
        intent = "WORKFLOW" if "then" in query else "SIMPLE" if any(w in query for w in ["distance", "calculate", "lookup"]) else "DISCOVERY"
        return Classification(intent=intent, topics=["road_trip"], required_entities=["route"])

class FakeExtractor:
    def extract(self, context):
        return dict(context.request.entities)

class FakePlanner:
    def plan(self, context):
        intent = context.classification.intent
        if intent == "GENERAL": return Plan(mode="DIRECT_RESPONSE")
        if intent == "HUMAN": return Plan(mode="HUMAN")
        available = [c for c in context.candidates if c.capability not in context.excluded]
        if not available: return Plan(mode="WORKFLOW")
        if intent == "SIMPLE" and available[0].tools:
            return Plan(mode="DIRECT_TOOL", steps=[Step(id="tool",handle=available[0].handle,capability=available[0].capability, kind="TOOL", dependency=available[0].tools[0])])
        chosen = available[:2] if intent == "WORKFLOW" else available[:1]
        return Plan(mode="WORKFLOW" if intent == "WORKFLOW" else "EXPERT", steps=[Step(id="step-"+str(i),handle=c.handle,capability=c.capability, kind="EXPERT",requires=["step-0"] if i else [],mappings={"prior":"step-0.summary"} if i else {}) for i,c in enumerate(chosen)])

class FakeExecutor:
    def invoke(self, invocation):
        return Observation(summary="Simulated read-only result for " + invocation.capability)

class FakeEvaluator:
    def evaluate(self, context):
        return bool(context.evidence) and all(e["satisfied"] for e in context.evidence)
