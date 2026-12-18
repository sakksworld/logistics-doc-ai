# Logistics Document AI

**Automated intake, extraction and validation of logistics documents with an LLM and n8n.**

Freight and 3PL teams retype invoices and bills of lading (BOLs) into spreadsheets and ERPs by hand. This project automates that work. Documents arriving by email are read by an LLM (Claude or OpenAI), turned into structured data, checked against business rules, and then either logged straight to Google Sheets or sent to a human reviewer in Slack.

Built by Samuel Kamau.

## How it works

```mermaid
flowchart LR
    A[Gmail: new email<br/>with PDF attachment] --> C[n8n: split attachments]
    B[Webhook upload] --> C
    C --> D[FastAPI /extract]
    D --> E[PDF text extraction<br/>pdfplumber]
    E --> F[LLM structured extraction<br/>Claude tool use / OpenAI JSON]
    F --> G[Business-rule validation]
    G --> H{Needs review?}
    H -- no --> I[Append row to<br/>Google Sheet]
    H -- yes --> J[Slack alert with<br/>the exact problems]
    D -. failure after 3 retries .-> K[Slack failure alert]
```

### What gets extracted
Document type, number and date; shipper and consignee; carrier, origin and destination; line items (description, quantity, unit price, amount, weight); subtotal, tax, total and currency; total weight, piece count and PO number.

### What gets validated
- Required fields for each document type (an invoice needs a total, a BOL needs origin and destination, and so on).
- Line items × unit price = line amount.
- Line amounts add up to the subtotal, and subtotal + tax = total.
- BOL line weights add up to the total weight.
- Dates are valid and not in the future.

A document with any **error** is routed to review. **Warnings** (for example a missing carrier) are logged alongside the row.

### Reliability and security
- The LLM is forced to return schema-matching JSON (Claude tool use), and the result is validated with Pydantic.
- The prompt tells the model never to guess: a missing field stays empty and is caught by validation.
- n8n retries the API call 3 times, and failures go to a separate alert path.
- Optional `X-API-Key` shared secret between n8n and the API, with a 10 MB upload limit.
- Provider choice is a config switch (`anthropic`, `openai`, or the offline `mock`).

## Project layout

```
app/
  main.py          FastAPI service (/extract, /extract-text, /health)
  llm.py           Claude, OpenAI and offline mock extractors
  extract_text.py  PDF/text handling
  validate.py      Business rules
  schemas.py       Pydantic data models
n8n/
  logistics-doc-workflow.json   Importable n8n workflow
samples/           Sample invoice, invoice with a wrong total, and BOL (PDF)
tests/             Pytest suite (runs offline)
```

## Quick start

### 1. Run the API locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # add your ANTHROPIC_API_KEY or OPENAI_API_KEY
set -a; source .env; set +a
uvicorn app.main:app --reload
```
Open http://localhost:8000/docs for the interactive API, or:
```bash
curl -F file=@samples/invoice_total_mismatch.pdf \
     -H "X-API-Key: $SERVICE_API_KEY" localhost:8000/extract
```
No API key yet? Set `LLM_PROVIDER=mock` to run the whole pipeline offline against the sample documents.

### 2. Run the full stack (API + n8n)
```bash
cp .env.example .env   # fill in the values
docker compose up --build
```
Then in n8n (http://localhost:5678):
1. **Workflows → Import from file** → `n8n/logistics-doc-workflow.json`.
2. Connect your Gmail, Google Sheets and Slack credentials on the three nodes that use them.
3. Create a Google Sheet with a tab named `Processed` and the header row:
   `Received, File, Type, Number, Date, Shipper, Consignee, Origin, Destination, Total, Currency, Weight kg, PO, Warnings`.
   Put the sheet's ID in `SHEET_ID`.
4. Test without email:
   ```bash
   curl -F file=@samples/bill_of_lading.pdf http://localhost:5678/webhook-test/logistics-doc
   ```

### Running n8n without Docker
n8n needs **Node.js 24 or newer**. Start it with `N8N_LISTEN_ADDRESS=0.0.0.0` on machines without IPv6, or it exits with "address '::' is not available". Set `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` so the workflow can read `DOC_API_URL`, `SERVICE_API_KEY`, `SHEET_ID` and `SLACK_REVIEW_CHANNEL`.

Smoke test once the workflow is active:
```bash
./scripts/smoke_test.sh            # posts the three sample PDFs to the n8n webhook
```

### 3. Run the tests
```bash
pytest -q
```

## What has been tested
- **Unit and API tests** (`pytest`): extraction, validation rules, API-key auth and unsupported files.
- **End to end through n8n 2.x**: the workflow was imported and the three sample PDFs were posted to its webhook. The clean invoice and the BOL were routed to the sheet branch with every column filled. The invoice with the wrong total was routed to the Slack review branch with the message "Subtotal + tax = 7616.00, but total is 7916.00".
- **Failure path**: with the API stopped, n8n retried and then sent the "Extraction failed" alert.
- **Claude and OpenAI code paths**: checked against stand-in API servers to confirm the request format (forced tool call; JSON mode) and the parsing of responses.

## Example output
```json
{
  "file_name": "invoice_total_mismatch.pdf",
  "provider": "anthropic",
  "data": { "doc_type": "invoice", "document_number": "INV-2026-0413", "total": 7916.0, "...": "..." },
  "issues": [
    { "field": "total", "severity": "error",
      "message": "Subtotal + tax = 7616.00, but total is 7916.00." }
  ],
  "needs_review": true
}
```

## Extending it
- **Scanned documents:** add OCR (Tesseract) in `extract_text.py`, or send page images to a vision model.
- **More document types:** air waybills and proof of delivery. Add a `DocType`, its fields and its rules.
- **ERP/TMS sync:** replace the Google Sheets node with an HTTP node that posts to the client's system.
- **Matching:** check invoice totals against the PO or rate confirmation before approving payment.
