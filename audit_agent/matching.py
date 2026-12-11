"""Matching invoices to bank payments.

This part is plain, predictable code on purpose: routine work is done by systems,
and anything unusual is flagged for a person to judge.
"""
import datetime

WINDOW_DAYS = 60


def match_invoice(fields, bank_lines):
    """Compare one invoice with the bank lines. Returns (status, matched_line_ids).

    status is one of: ok, amount_mismatch, unpaid, duplicate_payment."""
    number = fields["invoice_number"]
    supplier = fields["supplier"].upper()
    total = fields["total"]
    invoice_date = datetime.date.fromisoformat(fields["invoice_date"])

    # First choice: the bank line quotes the invoice number.
    hits = [b for b in bank_lines if number in b["description"]]

    # Fallback: same supplier, same amount, paid within the window after the invoice.
    if not hits:
        for b in bank_lines:
            paid_on = datetime.date.fromisoformat(b["date"])
            if (supplier in b["description"] and round(abs(b["amount"]), 2) == total
                    and invoice_date <= paid_on <= invoice_date + datetime.timedelta(days=WINDOW_DAYS)):
                hits.append(b)

    ids = [b["line_id"] for b in hits]
    if not hits:
        return "unpaid", ids
    if len(hits) > 1:
        return "duplicate_payment", ids
    if round(abs(hits[0]["amount"]), 2) != total:
        return "amount_mismatch", ids
    return "ok", ids
