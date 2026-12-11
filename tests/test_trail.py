import copy

from audit_agent.trail import EvidenceTrail


def make_trail():
    trail = EvidenceTrail()
    trail.append("extract", "DOC-1", inputs="text one", output={"total": 10.0}, model="m:1")
    trail.append("match", "DOC-1", inputs={"total": 10.0}, output={"status": "ok"})
    trail.append("extract", "DOC-2", inputs="text two", output={"total": 20.0}, model="m:1")
    return trail


def test_new_trail_verifies():
    assert make_trail().verify() == (True, None)
    assert EvidenceTrail().verify() == (True, None)


def test_entries_are_chained():
    trail = make_trail()
    assert trail.entries[0]["prev_hash"] == "start"
    assert trail.entries[1]["prev_hash"] == trail.entries[0]["hash"]


def test_editing_an_entry_is_detected():
    trail = make_trail()
    trail.entries[1]["output"]["status"] = "unpaid"
    assert trail.verify() == (False, 1)


def test_deleting_an_entry_is_detected():
    trail = make_trail()
    del trail.entries[1]
    ok, bad_index = trail.verify()
    assert not ok


def test_reordering_is_detected():
    trail = make_trail()
    trail.entries[0], trail.entries[1] = trail.entries[1], trail.entries[0]
    assert not trail.verify()[0]


def test_inputs_are_stored_as_hashes_not_raw_text():
    trail = make_trail()
    assert "text one" not in str(trail.entries[0])
    assert len(trail.entries[0]["input_hash"]) == 64


def test_save_and_load_round_trip(tmp_path):
    trail = make_trail()
    path = tmp_path / "trail.jsonl"
    trail.save(path)
    loaded = EvidenceTrail.load(path)
    assert loaded.entries == trail.entries
    assert loaded.verify() == (True, None)


def test_tampering_with_saved_file_is_detected(tmp_path):
    trail = make_trail()
    path = tmp_path / "trail.jsonl"
    trail.save(path)
    text = path.read_text().replace('"total": 20.0', '"total": 2.0')
    path.write_text(text)
    assert not EvidenceTrail.load(path).verify()[0]


def test_for_document():
    trail = make_trail()
    assert [e["step"] for e in trail.for_document("DOC-1")] == ["extract", "match"]
