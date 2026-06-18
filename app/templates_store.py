"""Per-customer CI/PL layout templates.

A template controls only the *output* layout (which product-table columns appear,
their order/labels/grouping, titles, fixed notes, currency, net-weight offset).
The Document data model is a superset of fields; templates pick/arrange them.

Templates are stored one-per-file as JSON under ``data/templates``.
"""
from __future__ import annotations

import json
import os
import re
from typing import List, Optional

from pydantic import BaseModel, Field

# Field keys a column may reference (must be attributes of ProductLine).
KNOWN_KEYS = [
    "code", "size", "pkgs", "pcs", "cbm",
    "unit_price", "amount", "net_weight", "gross_weight",
]


class Column(BaseModel):
    key: str                       # one of KNOWN_KEYS
    group: str = ""                # top-header group label (consecutive equal -> merged)
    label: str = ""               # sub-header label
    width: float = 10
    align: str = "center"


class SheetTemplate(BaseModel):
    title: str                     # e.g. COMMERCIAL INVOICE
    columns: List[Column]
    show_trade_term: bool = False  # show trade term on the category row (CI)
    show_extras: bool = False      # render manual adjustment lines (CI)
    total_keys: List[str] = Field(default_factory=list)  # which columns get totals
    words: str = "none"            # "money" | "packages" | "none"


class TemplateConfig(BaseModel):
    id: str
    name: str
    customer_match: List[str] = Field(default_factory=list)  # consignee substrings
    is_default: bool = False
    currency: str = "U.S.DOLLARS"
    net_offset: float = 1000
    product_category: str = ""     # override; empty -> use Document value
    trade_term_default: str = ""   # override; empty -> use Document value
    notes: List[str] = Field(default_factory=list)
    ci: SheetTemplate
    pl: SheetTemplate


# --------------------------------------------------------------------------- #
# Default template — reproduces the original AMERICAN WOOD SOLUTIONS layout.
# --------------------------------------------------------------------------- #
def default_template() -> TemplateConfig:
    quantity = "QUANTITY"
    desc = "DESCRIPTION OF GOODS"
    ci_cols = [
        Column(key="code", group=desc, label="MARKS", width=11),
        Column(key="size", group=desc, label="SIZE", width=32),
        Column(key="pkgs", group=quantity, label="PKGS", width=8),
        Column(key="pcs", group=quantity, label="PCS", width=9),
        Column(key="cbm", group=quantity, label="M3", width=9),
        Column(key="unit_price", group="UNIT PRICE", label="USD/PCS", width=13),
        Column(key="amount", group="AMOUNT", label="(USD)", width=21),
    ]
    pl_cols = [
        Column(key="code", group=desc, label="MARKS", width=11),
        Column(key="size", group=desc, label="SIZE", width=32),
        Column(key="pkgs", group=quantity, label="PKGS", width=8),
        Column(key="pcs", group=quantity, label="PCS", width=9),
        Column(key="cbm", group=quantity, label="M3", width=9),
        Column(key="net_weight", group="N.W.", label="KGS", width=13),
        Column(key="gross_weight", group="G.W.", label="KGS", width=13),
    ]
    return TemplateConfig(
        id="default",
        name="默认版式 (Standard)",
        customer_match=[],
        is_default=True,
        ci=SheetTemplate(
            title="COMMERCIAL INVOICE",
            columns=ci_cols,
            show_trade_term=True,
            show_extras=True,
            total_keys=["pkgs", "pcs", "cbm", "amount"],
            words="money",
        ),
        pl=SheetTemplate(
            title="PACKING LIST",
            columns=pl_cols,
            show_trade_term=False,
            show_extras=False,
            total_keys=["pkgs", "pcs", "cbm", "net_weight", "gross_weight"],
            words="packages",
        ),
    )


class TemplateStore:
    def __init__(self, directory: str):
        self.dir = directory
        os.makedirs(self.dir, exist_ok=True)
        # Seed the default template on first run.
        if not os.path.exists(self._path("default")):
            self.save(default_template())

    def _path(self, tid: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", tid)
        return os.path.join(self.dir, f"{safe}.json")

    def list(self) -> List[TemplateConfig]:
        out = []
        for fn in sorted(os.listdir(self.dir)):
            if fn.endswith(".json"):
                with open(os.path.join(self.dir, fn), encoding="utf-8") as f:
                    out.append(TemplateConfig(**json.load(f)))
        return out

    def get(self, tid: str) -> Optional[TemplateConfig]:
        p = self._path(tid)
        if not os.path.exists(p):
            return None
        with open(p, encoding="utf-8") as f:
            return TemplateConfig(**json.load(f))

    def save(self, cfg: TemplateConfig) -> TemplateConfig:
        with open(self._path(cfg.id), "w", encoding="utf-8") as f:
            json.dump(cfg.model_dump(), f, ensure_ascii=False, indent=2)
        return cfg

    def delete(self, tid: str) -> bool:
        if tid == "default":
            return False
        p = self._path(tid)
        if os.path.exists(p):
            os.remove(p)
            return True
        return False

    def match(self, consignee: str) -> str:
        """Return the template id whose customer_match best matches the consignee.
        Falls back to a default template, else 'default'."""
        consignee = (consignee or "").upper()
        templates = self.list()
        matched = []
        for t in templates:
            for kw in t.customer_match:
                if kw and kw.upper() in consignee:
                    matched.append(t)
                    break
        pool = matched or templates
        for t in pool:
            if t.is_default:
                return t.id
        return pool[0].id if pool else "default"
