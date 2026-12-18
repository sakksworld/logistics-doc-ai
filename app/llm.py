"""LLM extraction providers: Anthropic (Claude), OpenAI, and an offline rule-based mock."""
from __future__ import annotations

import json
import os
import re
from typing import Protocol

from .schemas import DocType, LineItem, LogisticsDocument, Party

SYSTEM_PROMPT = """You extract structured data from logistics documents (commercial invoices and bills of lading).
Rules:
- Only use information present in the document. Never guess; leave a field null if it is not there.
- doc_type: "invoice" for invoices, "bill_of_lading" for BOLs, otherwise "unknown".
- Dates must be YYYY-MM-DD. Money values are plain numbers without currency symbols or commas.
- Convert weights to kilograms (1 lb = 0.453592 kg) and round to one decimal.
- currency is an ISO 4217 code (USD, EUR, KES...)."""


def _schema() -> dict:
    return LogisticsDocument.model_json_schema()


class Extractor(Protocol):
    name: str

    def extract(self, text: str) -> LogisticsDocument: ...


class AnthropicExtractor:
    name = "anthropic"

    def __init__(self) -> None:
        import anthropic

        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    def extract(self, text: str) -> LogisticsDocument:
        # Forcing a tool call gives us JSON that matches the schema.
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            tools=[{
                "name": "record_document",
                "description": "Record the fields extracted from the logistics document.",
                "input_schema": _schema(),
            }],
            tool_choice={"type": "tool", "name": "record_document"},
            messages=[{"role": "user", "content": f"<document>\n{text}\n</document>"}],
        )
        block = next(b for b in resp.content if b.type == "tool_use")
        return LogisticsDocument.model_validate(block.input)


class OpenAIExtractor:
    name = "openai"

    def __init__(self) -> None:
        from openai import OpenAI

        self.client = OpenAI()  # reads OPENAI_API_KEY
        self.model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

    def extract(self, text: str) -> LogisticsDocument:
        resp = self.client.chat.completions.create(
            model=self.model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT
                 + "\nReturn only a JSON object matching this JSON Schema:\n" + json.dumps(_schema())},
                {"role": "user", "content": text},
            ],
        )
        return LogisticsDocument.model_validate_json(resp.choices[0].message.content)


class MockExtractor:
    """Offline, rule-based extractor. Lets you demo and test the pipeline without an API key.
    It understands simple 'Label: value' documents such as the ones in samples/."""

    name = "mock"

    @staticmethod
    def _field(text: str, *labels: str) -> str | None:
        for label in labels:
            m = re.search(rf"^{label}\s*[:#]\s*(.+)$", text, re.I | re.M)
            if m:
                return m.group(1).strip()
        return None

    @staticmethod
    def _num(value: str | None) -> float | None:
        if not value:
            return None
        m = re.search(r"-?[\d,]+(?:\.\d+)?", value)
        return float(m.group(0).replace(",", "")) if m else None

    def extract(self, text: str) -> LogisticsDocument:
        f, n = self._field, self._num
        upper = text.upper()
        if "BILL OF LADING" in upper:
            doc_type = DocType.bill_of_lading
        elif "INVOICE" in upper:
            doc_type = DocType.invoice
        else:
            doc_type = DocType.unknown

        items: list[LineItem] = []
        for line in text.splitlines():
            # invoice rows:  Description | qty | unit price | amount
            m = re.match(r"^\s*(.+?)\s*\|\s*([\d.]+)\s*\|\s*([\d,.]+)\s*\|\s*([\d,.]+)\s*$", line)
            if m and doc_type == DocType.invoice:
                items.append(LineItem(description=m.group(1), quantity=float(m.group(2)),
                                      unit_price=n(m.group(3)), amount=n(m.group(4))))
                continue
            # BOL rows:  Description | pieces | weight kg
            m = re.match(r"^\s*(.+?)\s*\|\s*(\d+)\s*\|\s*([\d,.]+)\s*kg\s*$", line, re.I)
            if m and doc_type == DocType.bill_of_lading:
                items.append(LineItem(description=m.group(1), quantity=float(m.group(2)), weight_kg=n(m.group(3))))

        currency = f(text, "Currency")
        pieces = n(f(text, "Total Pieces", "Pieces"))
        return LogisticsDocument(
            doc_type=doc_type,
            document_number=f(text, "Invoice Number", "Invoice No", "BOL Number", "B/L No"),
            date=f(text, "Date", "Invoice Date", "Ship Date"),
            shipper=Party(name=f(text, "Shipper", "Seller"), address=f(text, "Shipper Address", "Seller Address")),
            consignee=Party(name=f(text, "Consignee", "Bill To", "Buyer"),
                            address=f(text, "Consignee Address", "Bill To Address", "Buyer Address")),
            carrier=f(text, "Carrier"),
            origin=f(text, "Origin", "Port of Loading"),
            destination=f(text, "Destination", "Port of Discharge"),
            line_items=items,
            subtotal=n(f(text, "Subtotal")),
            tax=n(f(text, "Tax")),
            total=n(f(text, "Total Due", "Total")),
            currency=currency.upper() if currency else None,
            total_weight_kg=n(f(text, "Total Weight")),
            pieces=int(pieces) if pieces is not None else None,
            po_number=f(text, "PO Number", "PO"),
        )


def get_extractor() -> Extractor:
    provider = os.getenv("LLM_PROVIDER", "").lower()
    if not provider:
        provider = "anthropic" if os.getenv("ANTHROPIC_API_KEY") else "openai" if os.getenv("OPENAI_API_KEY") else "mock"
    if provider == "anthropic":
        return AnthropicExtractor()
    if provider == "openai":
        return OpenAIExtractor()
    if provider == "mock":
        return MockExtractor()
    raise ValueError(f"Unknown LLM_PROVIDER '{provider}' (use anthropic, openai or mock)")
