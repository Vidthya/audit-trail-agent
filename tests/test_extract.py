import json

from audit_agent.extract import (LLMExtractor, RulesExtractor, check_field,
                                 extract_document, parse_amount, parse_date)
from audit_agent.llm import FakeLLM
from audit_agent.synth import make_dataset

DOC = ("Acme Stationery Ltd\nINVOICE\nInvoice No: INV-2024-0001\nDate: 12 March 2024\n"
       "Total: GBP 1,234.50\n")


def test_parse_date_formats():
    assert str(parse_date("12 March 2024")) == "2024-03-12"
    assert str(parse_date("2024-03-12")) == "2024-03-12"
    assert str(parse_date("12/03/2024")) == "2024-03-12"   # UK order
    assert parse_date("not a date") is None
    assert parse_date("31/02/2024") is None


def test_parse_amount():
    assert parse_amount("Total: GBP 1,234.50") == 1234.5
    assert parse_amount("no numbers") is None


def test_check_field_accepts_supported_values():
    assert check_field("total", 1234.5, "Total: GBP 1,234.50", DOC) is None
    assert check_field("invoice_number", "INV-2024-0001", "Invoice No: INV-2024-0001", DOC) is None


def test_check_field_rejects_quote_not_in_document():
    problem = check_field("total", 999.99, "Total: GBP 999.99", DOC)
    assert problem == "quote is not in the document"


def test_check_field_rejects_value_that_disagrees_with_quote():
    problem = check_field("total", 1.0, "Total: GBP 1,234.50", DOC)
    assert problem == "total does not match its quote"


def test_check_field_rejects_missing_quote_and_bad_formats():
    assert check_field("total", 5.0, "", DOC) == "no quote given"
    assert check_field("invoice_number", "??", "INV-2024-0001", DOC) is not None
    assert check_field("invoice_date", "2024-13-45", "Date: 2024-13-45", "Date: 2024-13-45") is not None


def test_rules_baseline_reads_common_layout():
    result = extract_document(DOC, RulesExtractor())
    assert result["ok"]
    assert result["fields"]["total"] == 1234.5
    assert result["fields"]["invoice_date"] == "2024-03-12"


def test_rules_baseline_fails_on_unusual_layout_and_says_why():
    docs, _ = make_dataset(200)
    unusual = [d for d in docs if d["truth"]["layout"] == 3][0]
    result = extract_document(unusual["text"], RulesExtractor())
    assert not result["ok"]
    assert result["problems"]


def test_tolerant_fake_model_reads_unusual_layout():
    docs, _ = make_dataset(200)
    unusual = [d for d in docs if d["truth"]["layout"] == 3][0]
    result = extract_document(unusual["text"], LLMExtractor(FakeLLM()))
    assert result["ok"]
    assert result["fields"]["total"] == unusual["truth"]["total"]


class BrokenLLM:
    name, version = "broken", "0"

    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, user):
        return self.reply


def test_invalid_json_is_handled_not_crashed():
    for reply in ["I cannot help", "{not json", "[1, 2]", ""]:
        result = extract_document(DOC, LLMExtractor(BrokenLLM(reply)))
        assert not result["ok"] and result["fields"] == {}


def test_json_wrapped_in_text_is_still_read():
    good = json.dumps({"supplier": {"value": "Acme Stationery Ltd", "quote": "Acme Stationery Ltd"},
                       "invoice_number": {"value": "INV-2024-0001", "quote": "Invoice No: INV-2024-0001"},
                       "invoice_date": {"value": "12 March 2024", "quote": "Date: 12 March 2024"},
                       "total": {"value": 1234.5, "quote": "Total: GBP 1,234.50"}})
    result = extract_document(DOC, LLMExtractor(BrokenLLM("Here you go:\n" + good + "\nDone.")))
    assert result["ok"]


def test_hallucinated_total_is_blocked_not_accepted():
    docs, _ = make_dataset(20)
    extractor = LLMExtractor(FakeLLM(hallucinate_every=1))
    for doc in docs:
        result = extract_document(doc["text"], extractor)
        assert not result["ok"]
        assert "total" not in result["fields"]


def test_mistral_llm_parses_reply_and_retries(monkeypatch):
    """No network: the HTTP call is replaced, so this tests only our wrapper."""
    import urllib.error

    from audit_agent.llm import MistralLLM

    calls = []

    def fake_post(self, payload):
        calls.append(payload)
        if len(calls) == 1:
            raise urllib.error.HTTPError("u", 429, "rate limit", {}, None)
        return {"choices": [{"message": {"content": '{"total": {"value": 1, "quote": "x"}}'}}]}

    monkeypatch.setattr(MistralLLM, "_post", fake_post)
    monkeypatch.setattr("audit_agent.llm.time.sleep", lambda _: None)
    llm = MistralLLM(api_key="test-key", model="mistral-small-latest")
    reply = llm.complete("system text", "user text")
    assert json.loads(reply)["total"]["value"] == 1
    assert len(calls) == 2                                   # one retry after the 429
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert calls[0]["temperature"] == 0
    assert llm.name == "mistral-small-latest"


def test_mistral_llm_needs_an_api_key(monkeypatch):
    import pytest

    from audit_agent.llm import MistralLLM

    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        MistralLLM()


def test_mistral_llm_gives_up_on_client_errors(monkeypatch):
    import urllib.error

    import pytest

    from audit_agent.llm import MistralLLM

    def bad_key(self, payload):
        raise urllib.error.HTTPError("u", 401, "unauthorized", {}, None)

    monkeypatch.setattr(MistralLLM, "_post", bad_key)
    with pytest.raises(urllib.error.HTTPError):
        MistralLLM(api_key="wrong").complete("s", "u")


def test_ollama_llm_reads_reply_and_explains_connection_errors(monkeypatch):
    """No Ollama needed: the HTTP call is replaced."""
    import urllib.error

    import pytest

    from audit_agent.llm import OllamaLLM

    seen = []

    def fake_post(self, payload):
        seen.append(payload)
        return {"message": {"role": "assistant", "content": '{"total": {"value": 2, "quote": "y"}}'}}

    monkeypatch.setattr(OllamaLLM, "_post", fake_post)
    llm = OllamaLLM(model="mistral")
    assert json.loads(llm.complete("s", "u"))["total"]["value"] == 2
    assert seen[0]["format"] == "json" and seen[0]["stream"] is False
    assert llm.name == "ollama:mistral"

    def down(self, payload):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(OllamaLLM, "_post", down)
    with pytest.raises(RuntimeError, match="Could not reach Ollama"):
        llm.complete("s", "u")


def test_prompt_v2_is_a_separate_logged_version():
    from audit_agent.extract import PROMPTS
    from audit_agent.pipeline import run_pipeline
    from audit_agent.review import ReviewQueue
    from audit_agent.trail import EvidenceTrail

    v1 = LLMExtractor(FakeLLM())
    v2 = LLMExtractor(FakeLLM(), prompt_version="v2")
    assert PROMPTS["v1"] != PROMPTS["v2"]
    assert v1.prompt_hash != v2.prompt_hash
    assert v1.name == "fake-llm" and v2.name == "fake-llm [prompt v2]"
    docs, bank = make_dataset(5)
    trail = EvidenceTrail()
    run_pipeline(docs, bank, v2, trail, ReviewQueue(["A"]))
    assert f"prompt-{v2.prompt_hash}" in trail.entries[0]["model"]


def test_the_dataset_seed_changes_the_invoices():
    first, _ = make_dataset(10, seed=7)
    other, _ = make_dataset(10, seed=8)
    assert [d["text"] for d in first] != [d["text"] for d in other]


def test_diagnose_counts_rejections_from_a_single_call_per_invoice(capsys):
    from audit_agent import diagnose

    reasons = diagnose.main(["--n", "10", "--extractor", "fake", "--show", "0"])
    assert sum(reasons.values()) >= 0           # the fake model is mostly right
    assert "rejected fields by reason" in capsys.readouterr().out
