"""Parse a Bill of Lading (提单) PDF.

PDF text extraction order is unreliable across carriers/forwarders, so we rely
on regex patterns with fallbacks rather than positional parsing.  Everything
extracted here is surfaced in the editable preview for the user to confirm.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

from pypdfium2 import PdfDocument


@dataclass
class BlData:
    container_no: str = ""
    seal_no: str = ""
    container_type: str = ""
    gross_weight: Optional[float] = None   # KGS
    cbm: Optional[float] = None
    pkgs: Optional[int] = None
    po_no: str = ""
    consignee_name: str = ""
    consignee_address: str = ""
    warnings: List[str] = field(default_factory=list)
    raw_text: str = ""


_COMPANY = r"(?:CORPORATION|CORP|LIMITED|LTD|INC|LLC|COMPANY|PRODUCTS|SOLUTIONS)"


def _extract_text(path: str) -> str:
    doc = PdfDocument(path)
    parts = []
    for i in range(len(doc)):
        parts.append(doc[i].get_textpage().get_text_range())
    return "\n".join(parts)


def _is_container_type(tok: str) -> bool:
    """Container size/type codes like 40HQ, 40HC, 20GP, 45HC, 40RH.

    Pattern: 2 digits + 2-3 letters (+ optional trailing digit), short token.
    Seal numbers (e.g. 32715308, YMAU972936, A4251358053) won't match this.
    """
    tok = tok.replace("'", "").replace('"', "").upper()
    return bool(re.fullmatch(r"\d{2}[A-Z]{2,3}\d?", tok))


def parse_bl(path: str) -> BlData:
    """Read the PDF text, then parse it."""
    return parse_bl_text(_extract_text(path))


def parse_bl_text(text: str) -> BlData:
    """Parse B/L fields from already-extracted text (kept separate so it can be
    unit-tested with synthetic text)."""
    bl = BlData(raw_text=text)

    # Container / seal / type are written together but the ORDER varies between
    # carriers, e.g.:
    #   OOLU8909071/32715308/40HQ   -> container / seal / type
    #   JXLU6250603/40HC/A4251358053 -> container / type / seal
    # So we find the container number, then classify the two other tokens.
    m = re.search(
        r"([A-Z]{4}\d{6,7})\s*/\s*([A-Z0-9'\"]+)\s*/\s*([A-Z0-9'\"]+)", text
    )
    if m:
        bl.container_no = m.group(1)
        t2, t3 = m.group(2), m.group(3)
        if _is_container_type(t2) and not _is_container_type(t3):
            bl.container_type, bl.seal_no = t2, t3
        elif _is_container_type(t3) and not _is_container_type(t2):
            bl.seal_no, bl.container_type = t2, t3
        else:
            # Ambiguous: fall back to the common container/seal/type order.
            bl.seal_no, bl.container_type = t2, t3
            bl.warnings.append("提单柜号/封号顺序不确定，请人工核对封号")
    else:
        # Fallback: a lone container number anywhere.
        m2 = re.search(r"\b([A-Z]{4}\d{6,7})\b", text)
        if m2:
            bl.container_no = m2.group(1)
        bl.warnings.append("提单未能可靠识别 柜号/封号，请人工核对")

    # Gross weight (KGS)
    m = re.search(r"([\d,]+\.\d+)\s*KGS", text, re.IGNORECASE)
    if m:
        bl.gross_weight = float(m.group(1).replace(",", ""))
    else:
        bl.warnings.append("提单未能识别 毛重(KGS)，请人工填写")

    # Measurement (CBM)
    m = re.search(r"([\d,]+\.\d+)\s*CBM", text, re.IGNORECASE)
    if m:
        bl.cbm = float(m.group(1).replace(",", ""))

    # Packages
    m = re.search(r"(\d+)\s*PKGS", text, re.IGNORECASE)
    if m:
        bl.pkgs = int(m.group(1))

    # PO number
    m = re.search(r"PO\s*NO\.?\s*:?\s*([0-9]+)", text, re.IGNORECASE)
    if m:
        bl.po_no = m.group(1)

    # Consignee: take the first "NAME \n ADD.: address" pair.
    m = re.search(
        rf"([A-Z][A-Z0-9 &.,'\-]+?{_COMPANY})\s*\n\s*ADD[.:]+\s*([^\n]+)",
        text,
    )
    if m:
        bl.consignee_name = m.group(1).strip()
        bl.consignee_address = m.group(2).strip()
    else:
        bl.warnings.append("提单未能识别 收货人(Consignee)，请人工填写")

    return bl
