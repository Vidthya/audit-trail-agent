import pytest

from audit_agent.review import ReviewQueue
from audit_agent.trail import EvidenceTrail


def test_round_robin_assignment():
    queue = ReviewQueue(["Ann", "Bo"])
    assert [queue.assign(f"D{i}", "unpaid") for i in range(4)] == ["Ann", "Bo", "Ann", "Bo"]


def test_needs_a_named_reviewer():
    with pytest.raises(ValueError):
        ReviewQueue([])


def test_only_assigned_reviewer_can_decide():
    queue, trail = ReviewQueue(["Ann", "Bo"]), EvidenceTrail()
    queue.assign("D1", "unpaid")
    with pytest.raises(PermissionError):
        queue.decide(trail, "D1", "Bo", "approved")
    assert queue.items["D1"]["decision"] is None


def test_decision_is_logged_with_reviewer_name():
    queue, trail = ReviewQueue(["Ann"]), EvidenceTrail()
    queue.assign("D1", "unpaid")
    queue.decide(trail, "D1", "Ann", "rejected", "no payment found")
    entry = trail.entries[-1]
    assert entry["step"] == "review_decision" and entry["reviewer"] == "Ann"
    assert entry["output"] == {"decision": "rejected", "note": "no payment found"}
    assert queue.open_items() == {}


def test_bad_inputs_are_rejected():
    queue, trail = ReviewQueue(["Ann"]), EvidenceTrail()
    queue.assign("D1", "x")
    with pytest.raises(ValueError):
        queue.decide(trail, "D1", "Ann", "maybe")
    with pytest.raises(KeyError):
        queue.decide(trail, "D9", "Ann", "approved")
