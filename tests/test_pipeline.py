from audit_agent.evaluate import evaluate
from audit_agent.extract import LLMExtractor, RulesExtractor
from audit_agent.llm import FakeLLM
from audit_agent.pipeline import run_pipeline
from audit_agent.review import ReviewQueue
from audit_agent.synth import make_dataset
from audit_agent.trail import EvidenceTrail


def run(extractor, n=150):
    docs, bank = make_dataset(n)
    trail, queue = EvidenceTrail(), ReviewQueue(["Auditor A", "Auditor B"])
    results = run_pipeline(docs, bank, extractor, trail, queue)
    return docs, results, trail, queue


def test_every_exception_goes_to_a_named_reviewer():
    docs, results, trail, queue = run(LLMExtractor(FakeLLM()))
    for result in results:
        if result["status"] != "ok":
            assert result["reviewer"] in ("Auditor A", "Auditor B")
            assert result["doc_id"] in queue.items
        else:
            assert result["reviewer"] is None


def test_trail_has_every_step_and_is_intact():
    docs, results, trail, queue = run(LLMExtractor(FakeLLM()))
    assert trail.verify() == (True, None)
    for result in results:
        steps = [e["step"] for e in trail.for_document(result["doc_id"])]
        assert steps[0] == "extract"
        if result["status"] != "ok":
            assert steps[-1] == "assign"


def test_extract_entries_record_model_prompt_and_quotes():
    docs, results, trail, queue = run(LLMExtractor(FakeLLM()), n=20)
    entry = trail.for_document("DOC-0001")[0]
    assert entry["model"].startswith("fake-llm:test:prompt-")
    assert set(entry["source"]["quotes"]) == {"supplier", "invoice_number", "invoice_date", "total"}


def test_failed_extraction_is_never_silently_accepted():
    docs, results, trail, queue = run(RulesExtractor())
    failed = [r for r in results if r["status"] == "extraction_failed"]
    assert failed                                   # the baseline does fail on odd layouts
    for r in failed:
        assert r["reviewer"] and r["problems"]
        assert r["doc_id"] in queue.items


def test_hallucinations_never_reach_accepted_results():
    docs, results, trail, queue = run(LLMExtractor(FakeLLM(hallucinate_every=3)))
    truth = {d["doc_id"]: d["truth"] for d in docs}
    blocked = 0
    for r in results:
        if r["status"] == "extraction_failed":
            blocked += 1
        else:
            assert r["fields"]["total"] == truth[r["doc_id"]]["total"]
    assert blocked > 0


def test_evaluation_report_for_baseline_and_fake():
    docs, bank = make_dataset(200)
    base = evaluate(docs, bank, RulesExtractor())
    fake = evaluate(docs, bank, LLMExtractor(FakeLLM()))
    assert base["trail_intact"] and fake["trail_intact"]
    assert fake["all_fields_correct"] > base["all_fields_correct"]
    assert fake["exception_recall"] == 1.0
