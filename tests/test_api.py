from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.llm import MockExtractor
from app.main import app, extractor_dep
from app.schemas import DocType, LineItem, LogisticsDocument, Party
from app.validate import validate

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

app.dependency_overrides[extractor_dep] = lambda: MockExtractor()
client = TestClient(app)


def post(name: str):
    with open(SAMPLES / name, "rb") as fh:
        return client.post("/extract", files={"file": (name, fh, "application/pdf")})


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_clean_invoice_passes():
    r = post("invoice_ok.pdf")
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["doc_type"] == "invoice"
    assert body["data"]["document_number"] == "INV-2026-0412"
    assert body["data"]["total"] == 7616.0
    assert len(body["data"]["line_items"]) == 3
    assert body["needs_review"] is False


def test_invoice_with_wrong_total_needs_review():
    body = post("invoice_total_mismatch.pdf").json()
    assert body["needs_review"] is True
    assert any(i["field"] == "total" for i in body["issues"])


def test_bill_of_lading():
    body = post("bill_of_lading.pdf").json()
    d = body["data"]
    assert d["doc_type"] == "bill_of_lading"
    assert d["carrier"] == "Northline Trucking Co."
    assert d["total_weight_kg"] == 626.5 and d["pieces"] == 14
    assert body["needs_review"] is False


def test_text_endpoint():
    r = client.post("/extract-text", json={"text": "Hello, can you call me back?"})
    assert r.status_code == 200
    assert r.json()["needs_review"] is True  # unknown doc type


def test_unsupported_file_rejected():
    r = client.post("/extract", files={"file": ("photo.png", b"\x89PNG....", "image/png")})
    assert r.status_code == 415


def test_api_key_enforced(monkeypatch):
    monkeypatch.setenv("SERVICE_API_KEY", "secret")
    assert post("invoice_ok.pdf").status_code == 401
    with open(SAMPLES / "invoice_ok.pdf", "rb") as fh:
        r = client.post("/extract", files={"file": ("invoice_ok.pdf", fh)}, headers={"X-API-Key": "secret"})
    assert r.status_code == 200


@pytest.mark.parametrize("weights,total,ok", [([400.0, 226.5], 626.5, True), ([400.0, 200.0], 626.5, False)])
def test_bol_weight_rule(weights, total, ok):
    doc = LogisticsDocument(
        doc_type=DocType.bill_of_lading, document_number="B1", date="2026-01-05",
        shipper=Party(name="A"), consignee=Party(name="B"), carrier="C", origin="X", destination="Y",
        pieces=2, total_weight_kg=total, line_items=[LineItem(weight_kg=w) for w in weights],
    )
    errors = [i for i in validate(doc) if i.severity == "error"]
    assert (not errors) == ok
