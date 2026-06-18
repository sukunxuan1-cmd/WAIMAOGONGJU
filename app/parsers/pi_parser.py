"""Parse a PI (Proforma Invoice) .xls and extract header + product price rows.

Robust to small row shifts: we locate fields by their labels rather than fixed
coordinates.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

import xlrd


@dataclass
class PiProduct:
    code: str
    size: str
    pkgs: float          # PACKS / 包数
    pcs: float           # PIECES
    unit_price: float
    amount: float


@dataclass
class PiData:
    po_no: str = ""
    pi_no: str = ""
    date: str = ""
    trade_term: str = ""
    shipping_port: str = ""
    destination_port: str = ""
    buyer_block: str = ""
    description: str = ""
    products: List[PiProduct] = field(default_factory=list)


def _num(v) -> float:
    if v in ("", None):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _after_label(text: str) -> str:
    """Return the part after the first ':' in a 'LABEL: value' cell."""
    return text.split(":", 1)[1].strip() if ":" in text else text.strip()


def parse_pi(path: str) -> PiData:
    wb = xlrd.open_workbook(path)
    sh = wb.sheet_by_index(0)

    # Flatten cells into a dict for label scanning.
    data = PiData()
    header_row: Optional[int] = None
    col = {}

    for r in range(sh.nrows):
        for c in range(sh.ncols):
            raw = sh.cell_value(r, c)
            if not isinstance(raw, str):
                continue
            text = raw.replace("\xa0", " ").strip()
            up = text.upper()
            if up.startswith("P.O. NO"):
                data.po_no = _after_label(text)
            elif up.startswith("P.I. NO"):
                data.pi_no = _after_label(text)
            elif up.startswith("DATE"):
                data.date = _after_label(text)
            elif up.startswith("TRADE TERM"):
                data.trade_term = _after_label(text)
            elif up.startswith("SHIPPING PORT"):
                data.shipping_port = _after_label(text)
            elif up.startswith("DESTINATION PORT"):
                data.destination_port = _after_label(text)
            elif up.startswith("BUYER"):
                data.buyer_block = text
            elif up.startswith("DESCRIPTION"):
                data.description = _after_label(text)
            elif up == "PRODUCT CODE":
                header_row = r

    # Map the product-table columns by their header labels.
    if header_row is not None:
        for c in range(sh.ncols):
            v = sh.cell_value(header_row, c)
            if isinstance(v, str):
                key = v.replace("\n", " ").strip().upper()
                col[key] = c

        def cidx(*names, default=None):
            for n in names:
                if n in col:
                    return col[n]
            return default

        c_code = cidx("PRODUCT CODE", default=0)
        c_size = cidx("SIZE", default=1)
        c_pkgs = cidx("PACKS", "PKGS", default=4)
        c_pcs = cidx("PIECES", "PCS", default=5)
        c_price = cidx("UNIT PRICE (USD/PCS)", "UNIT PRICE", default=6)
        c_amt = cidx("AMOUNT", default=7)

        for r in range(header_row + 1, sh.nrows):
            code = sh.cell_value(r, c_code)
            code = code.strip() if isinstance(code, str) else ""
            if not code:
                continue
            if code.upper().startswith("TOTAL"):
                break
            data.products.append(
                PiProduct(
                    code=code,
                    size=str(sh.cell_value(r, c_size)).strip(),
                    pkgs=_num(sh.cell_value(r, c_pkgs)),
                    pcs=_num(sh.cell_value(r, c_pcs)),
                    unit_price=_num(sh.cell_value(r, c_price)),
                    amount=_num(sh.cell_value(r, c_amt)),
                )
            )

    return data
