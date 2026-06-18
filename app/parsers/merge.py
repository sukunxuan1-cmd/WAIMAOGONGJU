"""Combine PI + loading detail + B/L into the editable Document model.

Join key between PI price rows and loading-detail CBM is the product CODE.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from app.models import Document, ProductLine
from app.parsers.bl_parser import BlData
from app.parsers.loading_parser import LoadingData
from app.parsers.pi_parser import PiData


def merge(
    pi: PiData,
    loading: LoadingData,
    bl: BlData,
    doc_date: Optional[str] = None,
    net_offset: float = 1000,
) -> Document:
    doc = Document()

    # --- header ---
    doc.po_no = pi.po_no or bl.po_no
    doc.pi_no = pi.pi_no
    doc.date = doc_date or date.today().isoformat()
    doc.consignee_name = bl.consignee_name
    doc.consignee_address = bl.consignee_address
    doc.shipped_from = pi.shipping_port
    doc.shipped_to = pi.destination_port
    if pi.description:
        doc.product_category = pi.description.replace("PRIMED MOULDING", "PRIMED WOOD MOULDING")
    # CI shows an FOB-style term; default suggestion is editable in the preview.
    doc.trade_term = f"FOB {pi.shipping_port}".strip() if pi.shipping_port else (pi.trade_term or "")

    # --- product lines (PI price rows + loading CBM) ---
    for p in pi.products:
        cbm = loading.cbm_for(p.code)
        line = ProductLine(
            code=p.code,
            size=p.size,
            pkgs=p.pkgs,
            pcs=p.pcs,
            cbm=round(cbm, 3) if cbm else 0,
            unit_price=p.unit_price,
            amount=round(p.pcs * p.unit_price, 2),
        )
        if cbm == 0:
            doc.warnings.append(f"产品 {p.code} 在装柜明细中未找到 CBM，请人工核对")
        doc.lines.append(line)

    # --- B/L derived ---
    doc.container_no = bl.container_no
    doc.seal_no = bl.seal_no
    doc.total_gross_weight = bl.gross_weight   # authoritative weight = B/L
    # Net weight is generally gross - 1000kg (packaging); editable in preview.
    doc.total_net_weight = (
        round(bl.gross_weight - net_offset, 3) if bl.gross_weight else None
    )

    # Cross-checks -> warnings (do not block).
    if bl.po_no and pi.po_no and bl.po_no != pi.po_no:
        doc.warnings.append(f"PO 号不一致：PI={pi.po_no} 提单={bl.po_no}")
    if bl.pkgs is not None and doc.total_pkgs and bl.pkgs != doc.total_pkgs:
        doc.warnings.append(f"包数不一致：明细合计={int(doc.total_pkgs)} 提单={bl.pkgs}")

    doc.warnings.extend(bl.warnings)
    return doc
