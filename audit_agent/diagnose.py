"""Why do a model's answers fail the grounding check?

    python -m audit_agent.diagnose --n 20 --extractor ollama --prompt v2

Calls the model once per invoice (so what you see is exactly what was checked),
prints the first few raw answers, then counts the reasons fields were rejected.
"""
import argparse
import json
from collections import Counter

from .extract import FIELDS, check_field
from .run import build_extractor
from .synth import make_dataset


def main(argv=None):
    parser = argparse.ArgumentParser(description="Count why fields fail the grounding check")
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--extractor", default="ollama", choices=["fake", "anthropic", "mistral", "ollama"])
    parser.add_argument("--prompt", default="v1", choices=["v1", "v2"])
    parser.add_argument("--show", type=int, default=3, help="how many raw answers to print")
    args = parser.parse_args(argv)

    documents, _ = make_dataset(args.n, seed=args.seed)
    extractor = build_extractor(args.extractor, args.prompt)
    reasons = Counter()
    for i, doc in enumerate(documents):
        raw = extractor.raw(doc["text"])
        for field in FIELDS:
            item = raw.get(field)
            if not isinstance(item, dict):
                reasons[f"{field}: missing"] += 1
                continue
            problem = check_field(field, item.get("value"), item.get("quote"), doc["text"])
            if problem:
                reasons[f"{field}: {problem}"] += 1
        if i < args.show:
            print(doc["text"])
            print(json.dumps(raw))
            print()
    print(f"{extractor.name}, {len(documents)} invoices, rejected fields by reason:")
    for reason, count in reasons.most_common():
        print(f"  {count:4d}  {reason}")
    return reasons


if __name__ == "__main__":
    main()
