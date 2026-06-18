"""Build the CI + PL workbook (two sheets) from a Document, reproducing the
layout/formatting of the customer's existing template.

We construct the workbook with openpyxl (rather than loading a binary .xls
template) so the product table can grow/shrink with the number of lines while
keeping consistent formatting.
"""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from app.generator.words import ci_total_say, pl_total_say
from app.models import Document

# Column layout: A..G = 1..7
COLS = 7

_THIN = Side(style="thin")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_COL_WIDTHS = {"A": 11, "B": 32, "C": 8, "D": 9, "E": 9, "F": 13, "G": 21}


def _fmt_num(v):
    """Show integers without trailing .0, keep decimals otherwise."""
    if v is None or v == "":
        return None
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _style_row(ws, row, *, border=True, align="center", bold=False, size=12):
    for c in range(1, COLS + 1):
        cell = ws.cell(row, c)
        cell.font = Font(name="Arial", size=size, bold=bold)
        cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
        if border:
            cell.border = _BOX


def _set(ws, coord, value, *, size=12, bold=False, align="center"):
    cell = ws[coord]
    cell.value = value
    cell.font = Font(name="Arial", size=size, bold=bold)
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
    return cell


def _merge(ws, rng):
    ws.merge_cells(rng)


def _build_sheet(ws, doc: Document, *, kind: str):
    """kind = 'CI' or 'PL'."""
    is_ci = kind == "CI"

    for col, w in _COL_WIDTHS.items():
        ws.column_dimensions[col].width = w

    # --- title ---
    _merge(ws, "A2:G2")
    _set(ws, "A2", "COMMERCIAL INVOICE" if is_ci else "PACKING LIST", size=20, bold=True)

    _merge(ws, "C3:F3")
    _set(ws, "C3", "ORIGINAL", size=16)

    # --- header right column ---
    _merge(ws, "F4:G4")
    _set(ws, "F4", f"P.O. NO.:{doc.po_no}", align="right")
    _merge(ws, "A5:E5")
    _set(ws, "A5", doc.consignee_name, align="left")
    _merge(ws, "F5:G5")
    _set(ws, "F5", f"NO.:{doc.pi_no}", align="right")
    _merge(ws, "A6:E6")
    _set(ws, "A6", doc.consignee_address, align="left")
    _merge(ws, "F6:G6")
    _set(ws, "F6", f"DATE:{doc.date}", align="right")

    _merge(ws, "A8:G8")
    _set(ws, "A8", doc.shipped_line(), align="left")

    # --- table: group header (row 10) + sub header (row 11) ---
    grp, sub = 10, 11
    _style_row(ws, grp)
    _style_row(ws, sub)
    _merge(ws, f"A{grp}:B{grp}")
    ws[f"A{grp}"] = "DESCRIPTION OF GOODS"
    _merge(ws, f"C{grp}:E{grp}")
    ws[f"C{grp}"] = "QUANTITY"
    if is_ci:
        ws[f"F{grp}"] = "UNIT PRICE"
        ws[f"G{grp}"] = "AMOUNT"
    else:
        ws[f"F{grp}"] = "N.W."
        ws[f"G{grp}"] = "G.W."

    ws[f"A{sub}"] = "MARKS"
    ws[f"B{sub}"] = "SIZE"
    ws[f"C{sub}"] = "PKGS"
    ws[f"D{sub}"] = "PCS"
    ws[f"E{sub}"] = "M3"
    if is_ci:
        ws[f"F{sub}"] = "USD/PCS"
        ws[f"G{sub}"] = "(USD)"
    else:
        _merge(ws, f"F{sub}:G{sub}")
        ws[f"F{sub}"] = "KGS"

    # --- category / trade-term row (row 12) ---
    cat = 12
    _style_row(ws, cat)
    _merge(ws, f"A{cat}:B{cat}")
    ws[f"A{cat}"] = doc.product_category
    if is_ci and doc.trade_term:
        _merge(ws, f"F{cat}:G{cat}")
        ws[f"F{cat}"] = doc.trade_term

    # --- product lines ---
    row = cat + 1
    for line in doc.lines:
        _style_row(ws, row)
        ws.cell(row, 1, line.code)
        ws.cell(row, 2, line.size)
        ws.cell(row, 3, _fmt_num(line.pkgs))
        ws.cell(row, 4, _fmt_num(line.pcs))
        ws.cell(row, 5, _fmt_num(round(line.cbm, 3)))
        if is_ci:
            ws.cell(row, 6, _fmt_num(line.unit_price))
            ws.cell(row, 7, _fmt_num(line.amount))
        else:
            ws.cell(row, 6, _fmt_num(line.net_weight))
            ws.cell(row, 7, _fmt_num(line.gross_weight))
        row += 1

    # --- extra adjustment lines (CI only, e.g. FREIGHT DIFFERENCE) ---
    if is_ci:
        for ex in doc.extra_lines:
            _style_row(ws, row)
            ws.cell(row, 1, ex.code)
            if ex.note:
                _merge(ws, f"B{row}:F{row}")
                ws.cell(row, 2, ex.note)
            ws.cell(row, 7, _fmt_num(ex.amount))
            row += 1

    # --- total row ---
    _style_row(ws, row, bold=False)
    ws.cell(row, 1, "TOTAL")
    ws.cell(row, 3, _fmt_num(doc.total_pkgs))
    ws.cell(row, 4, _fmt_num(doc.total_pcs))
    ws.cell(row, 5, _fmt_num(doc.total_cbm))
    if is_ci:
        ws.cell(row, 7, _fmt_num(doc.total_amount))
    else:
        ws.cell(row, 6, _fmt_num(doc.total_net_weight))
        ws.cell(row, 7, _fmt_num(doc.total_gross_weight))
    row += 1

    # --- words row ---
    _style_row(ws, row, align="left")
    _merge(ws, f"A{row}:G{row}")
    ws.cell(row, 1, ci_total_say(doc.total_amount, doc.currency) if is_ci
            else pl_total_say(int(doc.total_pkgs)))
    row += 1

    # --- container / seal rows ---
    for label, value in (
        ("CONTAINER NO. :  ", doc.container_no),
        ("SEAL NO.:  ", doc.seal_no),
    ):
        _style_row(ws, row, align="left")
        _merge(ws, f"A{row}:G{row}")
        ws.cell(row, 1, f"{label}{value}")
        row += 1

    return row


def build_workbook(doc: Document) -> Workbook:
    wb = Workbook()
    ci = wb.active
    ci.title = "CI"
    _build_sheet(ci, doc, kind="CI")
    pl = wb.create_sheet("PL")
    _build_sheet(pl, doc, kind="PL")
    return wb


def generate_bytes(doc: Document) -> bytes:
    wb = build_workbook(doc)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
