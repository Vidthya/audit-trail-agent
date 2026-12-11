from audit_agent.matching import match_invoice

FIELDS = {"supplier": "Acme Stationery Ltd", "invoice_number": "INV-2024-0001",
          "invoice_date": "2024-03-12", "total": 1000.0}


def line(line_id, date, description, amount):
    return {"line_id": line_id, "date": date, "description": description, "amount": amount}


def test_paid_in_full_by_reference():
    bank = [line("B1", "2024-04-01", "FASTER PAYMENT ACME STATIONERY LTD INV-2024-0001", -1000.0)]
    assert match_invoice(FIELDS, bank) == ("ok", ["B1"])


def test_paid_in_full_without_reference_uses_supplier_and_amount():
    bank = [line("B1", "2024-04-01", "FASTER PAYMENT ACME STATIONERY LTD", -1000.0)]
    assert match_invoice(FIELDS, bank) == ("ok", ["B1"])


def test_wrong_amount_is_flagged():
    bank = [line("B1", "2024-04-01", "FASTER PAYMENT ACME STATIONERY LTD INV-2024-0001", -900.0)]
    assert match_invoice(FIELDS, bank) == ("amount_mismatch", ["B1"])


def test_no_payment_is_unpaid():
    assert match_invoice(FIELDS, []) == ("unpaid", [])


def test_paid_twice_is_duplicate():
    bank = [line("B1", "2024-04-01", "PAYMENT ACME STATIONERY LTD INV-2024-0001", -1000.0),
            line("B2", "2024-04-02", "PAYMENT ACME STATIONERY LTD INV-2024-0001", -1000.0)]
    assert match_invoice(FIELDS, bank) == ("duplicate_payment", ["B1", "B2"])


def test_fallback_ignores_payments_outside_window_or_other_suppliers():
    late = [line("B1", "2025-01-01", "FASTER PAYMENT ACME STATIONERY LTD", -1000.0)]
    other = [line("B2", "2024-04-01", "FASTER PAYMENT SOMEONE ELSE LTD", -1000.0)]
    before = [line("B3", "2024-03-01", "FASTER PAYMENT ACME STATIONERY LTD", -1000.0)]
    assert match_invoice(FIELDS, late)[0] == "unpaid"
    assert match_invoice(FIELDS, other)[0] == "unpaid"
    assert match_invoice(FIELDS, before)[0] == "unpaid"
