"""Generate sample logistics PDFs for demos and tests: python samples/make_samples.py"""
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent


def write_pdf(name: str, lines: list[str]) -> None:
    c = canvas.Canvas(str(OUT / name), pagesize=letter)
    y = 740
    for line in lines:
        c.setFont("Helvetica-Bold" if line.isupper() else "Helvetica", 11)
        c.drawString(60, y, line)
        y -= 18
    c.save()


INVOICE = [
    "COMMERCIAL INVOICE",
    "Invoice Number: INV-2026-0412",
    "Date: 2026-11-28",
    "Seller: Pacific Freight Supplies LLC",
    "Seller Address: 410 Harbor Way, Oakland, CA 94607",
    "Bill To: Summit Outdoor Retail Inc.",
    "Bill To Address: 88 King St W, Toronto, ON M5H 1A1",
    "PO Number: PO-77815",
    "Currency: USD",
    "",
    "Description | Qty | Unit Price | Amount",
    "Steel roof rack crossbars | 40 | 85.00 | 3,400.00",
    "Cargo carrier 18 cu ft | 12 | 310.50 | 3,726.00",
    "Mounting hardware kit | 40 | 12.25 | 490.00",
    "",
    "Subtotal: 7,616.00",
    "Tax: 0.00",
    "Total Due: 7,616.00",
]

# Same invoice with an arithmetic error, to show the review path.
BAD_INVOICE = [l.replace("Total Due: 7,616.00", "Total Due: 7,916.00") for l in INVOICE]
BAD_INVOICE[1] = "Invoice Number: INV-2026-0413"

BOL = [
    "STRAIGHT BILL OF LADING",
    "BOL Number: BOL-558120",
    "Ship Date: 2026-12-02",
    "Shipper: Pacific Freight Supplies LLC",
    "Shipper Address: 410 Harbor Way, Oakland, CA 94607",
    "Consignee: Summit Outdoor Retail Inc.",
    "Consignee Address: 88 King St W, Toronto, ON M5H 1A1",
    "Carrier: Northline Trucking Co.",
    "Origin: Oakland, CA",
    "Destination: Toronto, ON",
    "",
    "Description | Pieces | Weight",
    "Roof rack crossbars (palletized) | 2 | 410.5 kg",
    "Cargo carriers (boxed) | 12 | 216.0 kg",
    "",
    "Total Pieces: 14",
    "Total Weight: 626.5 kg",
]

if __name__ == "__main__":
    write_pdf("invoice_ok.pdf", INVOICE)
    write_pdf("invoice_total_mismatch.pdf", BAD_INVOICE)
    write_pdf("bill_of_lading.pdf", BOL)
    print("Wrote samples to", OUT)
