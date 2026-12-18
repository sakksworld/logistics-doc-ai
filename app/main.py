"""FastAPI service: upload a logistics document, get validated structured data back."""
from __future__ import annotations

import logging
import os
import time

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel

from .extract_text import UnsupportedFile, extract_text
from .llm import Extractor, get_extractor
from .schemas import ExtractionResult
from .validate import validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("logistics-doc-ai")

MAX_BYTES = 10 * 1024 * 1024

app = FastAPI(
    title="Logistics Document AI",
    description="Extracts and validates data from invoices and bills of lading using an LLM.",
    version="1.0.0",
)


def check_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Optional shared-secret auth. Set SERVICE_API_KEY to require an X-API-Key header."""
    expected = os.getenv("SERVICE_API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def extractor_dep() -> Extractor:
    return get_extractor()


def _run(file_name: str, text: str, extractor: Extractor) -> ExtractionResult:
    start = time.perf_counter()
    try:
        doc = extractor.extract(text)
    except Exception as exc:  # provider/network/parse errors
        log.exception("Extraction failed for %s", file_name)
        raise HTTPException(status_code=502, detail=f"LLM extraction failed: {exc}") from exc
    issues = validate(doc)
    result = ExtractionResult(
        file_name=file_name,
        provider=extractor.name,
        data=doc,
        issues=issues,
        needs_review=any(i.severity == "error" for i in issues),
        processing_ms=int((time.perf_counter() - start) * 1000),
    )
    log.info("%s: %s via %s, %d issue(s), needs_review=%s",
             file_name, doc.doc_type.value, extractor.name, len(issues), result.needs_review)
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/extract", response_model=ExtractionResult, dependencies=[Depends(check_api_key)])
async def extract(file: UploadFile = File(...), extractor: Extractor = Depends(extractor_dep)) -> ExtractionResult:
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="File larger than 10 MB")
    try:
        text = extract_text(file.filename or "upload", content)
    except UnsupportedFile as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    return _run(file.filename or "upload", text, extractor)


class TextIn(BaseModel):
    text: str
    file_name: str = "text"


@app.post("/extract-text", response_model=ExtractionResult, dependencies=[Depends(check_api_key)])
def extract_from_text(body: TextIn, extractor: Extractor = Depends(extractor_dep)) -> ExtractionResult:
    """For documents that arrive as email bodies or OCR output rather than files."""
    return _run(body.file_name, body.text, extractor)
