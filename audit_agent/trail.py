"""The evidence trail.

Every step is written as one entry: what went in, where it came from, which model
and prompt produced the result, what came out, and who it is assigned to. Each entry
includes the hash of the one before, so any later edit breaks the chain and is
detected by verify().
"""
import datetime
import hashlib
import json


def sha256(value):
    if not isinstance(value, str):
        value = json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(value.encode()).hexdigest()


class EvidenceTrail:
    def __init__(self):
        self.entries = []

    def append(self, step, doc_id, inputs, output, source=None, model=None, reviewer=None):
        entry = {
            "index": len(self.entries),
            "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "step": step,
            "doc_id": doc_id,
            "input_hash": sha256(inputs),
            "source": source,        # where the evidence lives, e.g. quotes from the document
            "model": model,          # which model and prompt produced the output
            "output": output,
            "reviewer": reviewer,    # the named person responsible
            "prev_hash": self.entries[-1]["hash"] if self.entries else "start",
        }
        entry["hash"] = sha256({k: v for k, v in entry.items() if k != "hash"})
        self.entries.append(entry)
        return entry

    def verify(self):
        """Return (True, None) if the chain is intact, else (False, index_of_first_bad_entry)."""
        previous = "start"
        for entry in self.entries:
            body = {k: v for k, v in entry.items() if k != "hash"}
            if entry["prev_hash"] != previous or entry["hash"] != sha256(body):
                return False, entry["index"]
            previous = entry["hash"]
        return True, None

    def for_document(self, doc_id):
        return [e for e in self.entries if e["doc_id"] == doc_id]

    def save(self, path):
        with open(path, "w") as handle:
            for entry in self.entries:
                handle.write(json.dumps(entry, sort_keys=True, default=str) + "\n")

    @classmethod
    def load(cls, path):
        trail = cls()
        with open(path) as handle:
            trail.entries = [json.loads(line) for line in handle if line.strip()]
        return trail
