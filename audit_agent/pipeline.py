"""The whole flow: extract, check, match, flag, and log every step."""
from .extract import PROMPT_HASH, extract_document
from .matching import match_invoice


def run_pipeline(documents, bank_lines, extractor, trail, queue):
    """Process every document. Returns a list of one result dict per document."""
    model_id = f"{extractor.name}:{extractor.version}:prompt-{getattr(extractor, 'prompt_hash', PROMPT_HASH)}"
    results = []

    for doc in documents:
        doc_id = doc["doc_id"]
        extraction = extract_document(doc["text"], extractor)
        trail.append("extract", doc_id, inputs=doc["text"], model=model_id,
                     source={"quotes": extraction["quotes"]},
                     output={"fields": extraction["fields"], "problems": extraction["problems"]})

        if not extraction["ok"]:
            status, line_ids = "extraction_failed", []
            reviewer = queue.assign(doc_id, "; ".join(extraction["problems"]))
        else:
            status, line_ids = match_invoice(extraction["fields"], bank_lines)
            trail.append("match", doc_id, inputs=extraction["fields"],
                         source={"bank_lines": line_ids}, output={"status": status})
            reviewer = queue.assign(doc_id, status) if status != "ok" else None

        if reviewer:
            trail.append("assign", doc_id, inputs={"status": status},
                         output={"assigned_to": reviewer}, reviewer=reviewer)
        results.append({"doc_id": doc_id, "status": status, "fields": extraction["fields"],
                        "problems": extraction["problems"], "reviewer": reviewer})
    return results
