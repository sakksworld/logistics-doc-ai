"""Business-rule checks that decide whether a document needs a human review."""
from __future__ import annotations

from datetime import date

from .schemas import DocType, Issue, LogisticsDocument

TOLERANCE = 0.02  # currency / weight rounding tolerance


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(TOLERANCE, abs(b) * 0.001)


def validate(doc: LogisticsDocument) -> list[Issue]:
    issues: list[Issue] = []

    def err(field: str, msg: str) -> None:
        issues.append(Issue(field=field, severity="error", message=msg))

    def warn(field: str, msg: str) -> None:
        issues.append(Issue(field=field, severity="warning", message=msg))

    if doc.doc_type == DocType.unknown:
        err("doc_type", "Could not tell whether this is an invoice or a bill of lading.")

    if not doc.document_number:
        err("document_number", "Document number is missing.")

    if not doc.date:
        err("date", "Document date is missing.")
    else:
        try:
            d = date.fromisoformat(doc.date)
            if d > date.today():
                warn("date", f"Date {doc.date} is in the future.")
        except ValueError:
            err("date", f"Date '{doc.date}' is not in YYYY-MM-DD format.")

    if not doc.shipper.name:
        err("shipper.name", "Shipper name is missing.")
    if not doc.consignee.name:
        err("consignee.name", "Consignee name is missing.")

    if doc.doc_type == DocType.invoice:
        if doc.total is None:
            err("total", "Invoice total is missing.")
        if not doc.currency:
            warn("currency", "Currency is missing.")
        amounts = [li.amount for li in doc.line_items if li.amount is not None]
        if doc.line_items and doc.subtotal is not None and amounts:
            if not _close(sum(amounts), doc.subtotal):
                err("subtotal", f"Line items add up to {sum(amounts):.2f}, but subtotal is {doc.subtotal:.2f}.")
        for i, li in enumerate(doc.line_items):
            if None not in (li.quantity, li.unit_price, li.amount) and not _close(li.quantity * li.unit_price, li.amount):
                err(f"line_items[{i}].amount", f"{li.quantity} x {li.unit_price} != {li.amount}.")
        if None not in (doc.subtotal, doc.total):
            if not _close(doc.subtotal + (doc.tax or 0), doc.total):
                err("total", f"Subtotal + tax = {doc.subtotal + (doc.tax or 0):.2f}, but total is {doc.total:.2f}.")

    if doc.doc_type == DocType.bill_of_lading:
        if not doc.carrier:
            warn("carrier", "Carrier is missing.")
        if not doc.origin or not doc.destination:
            err("origin/destination", "Origin and destination are both required on a BOL.")
        if doc.pieces is None:
            warn("pieces", "Piece count is missing.")
        weights = [li.weight_kg for li in doc.line_items if li.weight_kg is not None]
        if doc.total_weight_kg is None:
            warn("total_weight_kg", "Total weight is missing.")
        elif weights and not _close(sum(weights), doc.total_weight_kg):
            err("total_weight_kg", f"Line weights add up to {sum(weights):.1f} kg, but total is {doc.total_weight_kg:.1f} kg.")

    return issues
