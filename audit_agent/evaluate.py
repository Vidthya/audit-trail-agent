"""Measuring an extractor against the known answers."""
from .extract import FIELDS
from .pipeline import run_pipeline
from .review import ReviewQueue
from .trail import EvidenceTrail


def evaluate(documents, bank_lines, extractor, reviewers=("Auditor A", "Auditor B")):
    trail, queue = EvidenceTrail(), ReviewQueue(reviewers)
    results = run_pipeline(documents, bank_lines, extractor, trail, queue)

    n = len(documents)
    field_correct = {f: 0 for f in FIELDS}
    all_fields_correct = 0
    tp = fp = fn = tn = 0
    exact_status = 0

    for doc, result in zip(documents, results):
        truth = doc["truth"]
        right = 0
        for f in FIELDS:
            if result["fields"].get(f) == truth[f]:
                field_correct[f] += 1
                right += 1
        all_fields_correct += right == len(FIELDS)

        flagged = result["status"] != "ok"
        really_bad = truth["status"] != "ok"
        tp += flagged and really_bad
        fp += flagged and not really_bad
        fn += (not flagged) and really_bad
        tn += (not flagged) and not really_bad
        exact_status += result["status"] == truth["status"]

    ok_chain, _ = trail.verify()
    return {
        "extractor": extractor.name,
        "documents": n,
        "field_accuracy": {f: field_correct[f] / n for f in FIELDS},
        "all_fields_correct": all_fields_correct / n,
        "sent_to_review": len(queue.items),
        "exception_precision": tp / (tp + fp) if tp + fp else None,
        "exception_recall": tp / (tp + fn) if tp + fn else None,
        "exact_status": exact_status / n,
        "trail_entries": len(trail.entries),
        "trail_intact": ok_chain,
    }


def format_report(rows):
    def pct(x):
        return "n/a" if x is None else f"{100 * x:.1f}%"

    lines = ["Extractor".ljust(34) + "all fields  to review  exc.precision  exc.recall  status exact",
             "-" * 96]
    for r in rows:
        lines.append(r["extractor"].ljust(34) + pct(r["all_fields_correct"]).rjust(10)
                     + str(r["sent_to_review"]).rjust(11) + pct(r["exception_precision"]).rjust(14)
                     + pct(r["exception_recall"]).rjust(12) + pct(r["exact_status"]).rjust(14))
    return "\n".join(lines)
