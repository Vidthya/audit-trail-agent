"""Exceptions go to named auditors. The system never closes one by itself."""


class ReviewQueue:
    def __init__(self, reviewers):
        if not reviewers:
            raise ValueError("at least one named reviewer is required")
        self.reviewers = list(reviewers)
        self.items = {}     # doc_id -> {"reviewer", "reason", "decision", "note"}
        self._next = 0

    def assign(self, doc_id, reason):
        reviewer = self.reviewers[self._next % len(self.reviewers)]  # round robin
        self._next += 1
        self.items[doc_id] = {"reviewer": reviewer, "reason": reason, "decision": None, "note": ""}
        return reviewer

    def decide(self, trail, doc_id, reviewer, decision, note=""):
        """Record a reviewer's decision. Only the assigned reviewer may decide."""
        item = self.items.get(doc_id)
        if item is None:
            raise KeyError(f"{doc_id} is not in the review queue")
        if reviewer != item["reviewer"]:
            raise PermissionError(f"{doc_id} is assigned to {item['reviewer']}, not {reviewer}")
        if decision not in ("approved", "rejected"):
            raise ValueError("decision must be 'approved' or 'rejected'")
        item["decision"], item["note"] = decision, note
        trail.append("review_decision", doc_id, inputs={"reason": item["reason"]},
                     output={"decision": decision, "note": note}, reviewer=reviewer)

    def open_items(self):
        return {d: i for d, i in self.items.items() if i["decision"] is None}
