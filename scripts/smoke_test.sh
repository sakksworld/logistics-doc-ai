#!/usr/bin/env bash
# Post the sample documents to the n8n webhook and print where each one was routed.
set -euo pipefail
URL="${1:-http://localhost:5678/webhook/logistics-doc}"
cd "$(dirname "$0")/../samples"
for f in invoice_ok.pdf invoice_total_mismatch.pdf bill_of_lading.pdf; do
  echo "== $f"
  curl -sS -m 90 -F "file=@$f" "$URL"; echo
done
