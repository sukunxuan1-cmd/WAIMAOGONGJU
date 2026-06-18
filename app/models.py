"""Editable document model shared by parsers, the merge step, the generator and
the web API.  This is the single source of truth that the preview UI edits."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ProductLine(BaseModel):
    code: str = ""                       # product CODE / MARKS, e.g. WM106
    size: str = ""                       # e.g. 11/16''x11/16''x 12'
    pkgs: float = 0                      # PKGS / 包数
    pcs: float = 0                       # PCS / total pieces
    cbm: float = 0                       # M3 / CBM  (from loading detail)
    unit_price: float = 0               # USD/PCS   (from PI)
    amount: float = 0                   # (USD)     = pcs * unit_price
    net_weight: Optional[float] = None  # N.W. KGS  (PL only)
    gross_weight: Optional[float] = None  # G.W. KGS (PL only)


class ExtraLine(BaseModel):
    """Manual adjustment line on the CI (e.g. FREIGHT DIFFERENCE)."""
    code: str = ""                       # column A label, e.g. FREIGHT DIFFERENCE
    note: str = ""                       # column B note, e.g. $3300-$3200
    amount: float = 0


class Document(BaseModel):
    # --- header ---
    po_no: str = ""                      # customer PO
    pi_no: str = ""                      # our PI
    date: str = ""                       # invoice date string, e.g. 2026-6-17
    consignee_name: str = ""             # from B/L consignee
    consignee_address: str = ""
    shipped_from: str = ""               # loading port / country
    shipped_to: str = ""                 # destination port / country
    product_category: str = "WHITE PRIMED WOOD MOULDING"
    trade_term: str = ""                 # e.g. FOB HO CHI MINH, VIETNAM
    currency: str = "U.S.DOLLARS"

    # --- body ---
    lines: List[ProductLine] = Field(default_factory=list)
    extra_lines: List[ExtraLine] = Field(default_factory=list)

    # --- B/L derived ---
    container_no: str = ""
    seal_no: str = ""
    total_net_weight: Optional[float] = None
    total_gross_weight: Optional[float] = None

    # diagnostics: which source each B/L-ish field came from, for the UI
    warnings: List[str] = Field(default_factory=list)

    # ----- computed totals -----
    @property
    def total_pkgs(self) -> float:
        return sum(l.pkgs for l in self.lines)

    @property
    def total_pcs(self) -> float:
        return sum(l.pcs for l in self.lines)

    @property
    def total_cbm(self) -> float:
        return round(sum(l.cbm for l in self.lines), 3)

    @property
    def total_amount(self) -> float:
        base = sum(l.amount for l in self.lines)
        extra = sum(e.amount for e in self.extra_lines)
        return round(base + extra, 2)

    def shipped_line(self) -> str:
        return f"SHIPPED FROM {self.shipped_from} TO {self.shipped_to}"
