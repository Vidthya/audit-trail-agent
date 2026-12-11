"""Command line:  python -m audit_agent.run --n 200 --extractor rules"""
import argparse
import json
import os

from .evaluate import evaluate, format_report
from .extract import LLMExtractor, RulesExtractor
from .llm import AnthropicLLM, FakeLLM, MistralLLM, OllamaLLM
from .pipeline import run_pipeline
from .review import ReviewQueue
from .synth import make_dataset
from .trail import EvidenceTrail


def build_extractor(kind, prompt="v1"):
    if kind == "rules":
        return RulesExtractor()
    if kind == "fake":
        return LLMExtractor(FakeLLM(), prompt)
    if kind == "anthropic":
        return LLMExtractor(AnthropicLLM(), prompt)
    if kind == "mistral":
        return LLMExtractor(MistralLLM(), prompt)
    if kind == "ollama":
        return LLMExtractor(OllamaLLM(), prompt)
    raise ValueError(f"unknown extractor: {kind}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Audit trail agent on synthetic invoices")
    parser.add_argument("--n", type=int, default=200, help="number of synthetic invoices")
    parser.add_argument("--extractor", nargs="+", default=["rules", "fake"],
                        choices=["rules", "fake", "anthropic", "mistral", "ollama"])
    parser.add_argument("--prompt", default="v1", choices=["v1", "v2"],
                        help="system prompt version for model extractors")
    parser.add_argument("--seed", type=int, default=7,
                        help="dataset seed; use a new seed to test on invoices not seen before")
    parser.add_argument("--out", default="outputs")
    args = parser.parse_args(argv)

    documents, bank_lines = make_dataset(args.n, seed=args.seed)
    rows = [evaluate(documents, bank_lines, build_extractor(kind, args.prompt)) for kind in args.extractor]
    print(format_report(rows))
    if "fake" in args.extractor:
        print("\nNote: 'fake-llm' is a test stand-in, not a language model. "
              "Only 'anthropic', 'mistral' and 'ollama' results say anything about a real model.")

    # Save the evidence trail and the results for the first extractor, for inspection.
    os.makedirs(args.out, exist_ok=True)
    trail, queue = EvidenceTrail(), ReviewQueue(["Auditor A", "Auditor B"])
    run_pipeline(documents, bank_lines, build_extractor(args.extractor[0], args.prompt), trail, queue)
    trail.save(os.path.join(args.out, "evidence_trail.jsonl"))
    with open(os.path.join(args.out, "report.json"), "w") as handle:
        json.dump(rows, handle, indent=2)
    print(f"\nSaved evidence trail ({len(trail.entries)} entries) and report to {args.out}/")


if __name__ == "__main__":
    main()
