"""Turn an uploaded file into plain text for the LLM."""
from __future__ import annotations

import io

import pdfplumber


class UnsupportedFile(ValueError):
    pass


def extract_text(file_name: str, content: bytes) -> str:
    name = file_name.lower()
    if name.endswith(".pdf") or content[:4] == b"%PDF":
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
        text = "\n\n".join(pages).strip()
        if not text:
            raise UnsupportedFile(
                "No text layer found in this PDF (likely a scan). Add OCR (e.g. Tesseract) "
                "or send it to a vision-capable model."
            )
        return text
    if name.endswith((".txt", ".csv", ".eml")):
        return content.decode("utf-8", errors="replace")
    raise UnsupportedFile(f"Unsupported file type: {file_name}")
