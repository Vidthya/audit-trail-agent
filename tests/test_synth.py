from audit_agent.synth import make_dataset


def test_dataset_is_reproducible():
    a = make_dataset(50, seed=3)
    b = make_dataset(50, seed=3)
    assert a == b


def test_different_seeds_differ():
    assert make_dataset(50, seed=1) != make_dataset(50, seed=2)


def test_truth_and_bank_lines_are_consistent():
    docs, bank = make_dataset(300)
    counts = {}
    for doc in docs:
        status = doc["truth"]["status"]
        counts[status] = counts.get(status, 0) + 1
    assert set(counts) == {"ok", "amount_mismatch", "unpaid", "duplicate_payment"}
    assert all(b["amount"] < 0 for b in bank)  # money out
    expected_lines = (counts["ok"] + counts["amount_mismatch"]
                      + 2 * counts["duplicate_payment"])
    assert len(bank) == expected_lines
