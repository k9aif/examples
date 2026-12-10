# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
What Granite Vision is asked to extract, per document type, in IBM's key-value format from the Granite Vision
model card: a JSON schema in the prompt, null for anything the document doesn't say, JSON only.
"""

from __future__ import annotations

import json
from typing import Any, Dict

SCHEMAS: Dict[str, Dict[str, Any]] = {
    "invoice": {
        "type": "object",
        "properties": {
            "invoice_number": {"type": "string", "description": "The invoice number"},
            "invoice_date": {"type": "string", "description": "The date the invoice was issued, as YYYY-MM-DD"},
            "due_date": {"type": "string", "description": "The payment due date, as YYYY-MM-DD"},
            "order_number": {"type": "string", "description": "The purchase order (PO) number"},
            "seller_name": {"type": "string", "description": "The company that issued the invoice"},
            "seller_tax_id": {"type": "string", "description": "The seller's tax identification number"},
            "buyer_name": {"type": "string", "description": "The company billed (Bill to)"},
            "currency": {"type": "string", "description": "The currency code, such as USD"},
            "subtotal": {"type": "string", "description": "The subtotal before tax, digits only, such as 1234.50"},
            "tax": {"type": "string", "description": "The tax amount, digits only"},
            "total_amount": {"type": "string", "description": "The total amount due, digits only"},
            "line_items": {
                "type": "array",
                "description": "Every line of the invoice table",
                "items": {"type": "object", "properties": {
                    "description": {"type": "string"}, "quantity": {"type": "number"},
                    "unit_price": {"type": "string", "description": "digits only"},
                    "amount": {"type": "string", "description": "digits only"}}},
            },
        },
    },
}

GENERIC = {"type": "object", "properties": {
    "document_title": {"type": "string"}, "document_date": {"type": "string"},
    "issuer": {"type": "string"}, "key_values": {"type": "object", "description": "Every labelled field and its value"},
    "tables": {"type": "array", "description": "Each table as a list of rows"}}}


def schema_for(document_type: str) -> Dict[str, Any]:
    return SCHEMAS.get(document_type, GENERIC)


def prompt_for(document_type: str, document_text: str = "") -> str:
    """IBM's key-value prompt (Granite Vision 5.0 model card), plus Granite Docling's reading of the page as a
    reference: the image is the source of truth, the text helps with small print."""
    reference = ""
    if document_text.strip():
        reference = ("\n\nThe same page as read by a document converter (for reference; the image is the source of "
                     "truth):\n" + document_text[:6000])
    return (f"Extract structured data from this document.\nReturn a JSON object matching this schema:\n"
            f"{json.dumps(schema_for(document_type), indent=2)}\nReturn null for fields you cannot find.\n"
            f"Return ONLY valid JSON.\nReturn an instance of the JSON with extracted values, not the schema itself."
            f"{reference}")
