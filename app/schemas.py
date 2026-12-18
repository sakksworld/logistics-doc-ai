"""Data models for extracted logistics documents."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class DocType(str, Enum):
    invoice = "invoice"
    bill_of_lading = "bill_of_lading"
    unknown = "unknown"


class Party(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None


class LineItem(BaseModel):
    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None
    weight_kg: Optional[float] = None


class LogisticsDocument(BaseModel):
    doc_type: DocType = DocType.unknown
    document_number: Optional[str] = Field(None, description="Invoice number or BOL number")
    date: Optional[str] = Field(None, description="Document date as YYYY-MM-DD")
    shipper: Party = Field(default_factory=Party)
    consignee: Party = Field(default_factory=Party)
    carrier: Optional[str] = None
    origin: Optional[str] = None
    destination: Optional[str] = None
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    currency: Optional[str] = Field(None, description="ISO 4217 code, e.g. USD")
    total_weight_kg: Optional[float] = None
    pieces: Optional[int] = None
    po_number: Optional[str] = None


class Issue(BaseModel):
    field: str
    severity: str  # "error" or "warning"
    message: str


class ExtractionResult(BaseModel):
    file_name: str
    provider: str
    data: LogisticsDocument
    issues: list[Issue]
    needs_review: bool
    processing_ms: int
