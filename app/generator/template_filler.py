"""Build the CI + PL workbook (two sheets) from a Document + a TemplateConfig.

The product table is column-driven: each sheet template lists the columns to
render (key/label/group), so different customers can have different columns
without code changes.  The header block (PO/PI/date/consignee/shipped) is shared.
"""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from app.generator.words import ci_total_say, pl_total_say
from app.models import Document
from app.templates_store import SheetTemplate, TemplateConfig, default_template

_THIN = Side(style="thin")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _fmt_num(v):
    if v is None or v == "":
        return None
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _font(size=12, bold=False):
    return Font(name="Arial", size=size, bold=bold)


def _align(h="center"):
    return Alignment(horizontal=h, vertical="center", wrap_text=True)


def _col(i):  # 1-based column index -> letter
    return get_column_letter(i)


def _set(ws, row, col, value, *, size=12, bold=False, align="center", border=False):
    cell = ws.cell(row, col, value)
    cell.font = _font(size, bold)
    cell.alignment = _align(align)
    if border:
        cell.border = _BOX
    return cell


def _merge(ws, r1, c1, r2, c2):
    """Merge a range, but skip degenerate/invalid ranges (single cell or
    start > end) so unusual column counts can never raise."""
    if c1 < 1 or c2 < 1 or r1 < 1 or r2 < 1:
        return
    if r1 > r2 or c1 > c2 or (r1 == r2 and c1 == c2):
        return
    ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)


def _style_table_row(ws, row, ncols, *, align="center"):
    for c in range(1, ncols + 1):
        cell = ws.cell(row, c)
        cell.font = _font(12)
        cell.alignment = _align(align)
        cell.border = _BOX


def _doc_total(doc: Document, key: str):
    return {
        "pkgs": doc.total_pkgs,
        "pcs": doc.total_pcs,
        "cbm": doc.total_cbm,
        "amount": doc.total_amount,
        "net_weight": doc.total_net_weight,
        "gross_weight": doc.total_gross_weight,
    }.get(key)


def _build_sheet(ws, doc: Document, sheet: SheetTemplate, cfg: TemplateConfig):
    cols = sheet.columns
    n = len(cols)
    category = cfg.product_category or doc.product_category
    trade_term = cfg.trade_term_default or doc.trade_term

    if n == 0:
        _set(ws, 2, 1, sheet.title, size=20, bold=True)
        return 3

    for i, col in enumerate(cols, start=1):
        ws.column_dimensions[_col(i)].width = col.width

    # ---- header block (shared) ----
    # Right column holds PO/PI/DATE; left holds consignee. Compute a split that
    # never overlaps for any column count.
    rcol = (n - 1) if n >= 4 else n
    left_end = rcol - 1

    _merge(ws, 2, 1, 2, n)
    _set(ws, 2, 1, sheet.title, size=20, bold=True)
    _merge(ws, 3, 1, 3, n)
    _set(ws, 3, 1, "ORIGINAL", size=16)

    _merge(ws, 4, rcol, 4, n)
    _set(ws, 4, rcol, f"P.O. NO.:{doc.po_no}", align="right")
    _merge(ws, 5, 1, 5, left_end)
    _set(ws, 5, 1, doc.consignee_name, align="left")
    _merge(ws, 5, rcol, 5, n)
    _set(ws, 5, rcol, f"NO.:{doc.pi_no}", align="right")
    _merge(ws, 6, 1, 6, left_end)
    _set(ws, 6, 1, doc.consignee_address, align="left")
    _merge(ws, 6, rcol, 6, n)
    _set(ws, 6, rcol, f"DATE:{doc.date}", align="right")
    _merge(ws, 8, 1, 8, n)
    _set(ws, 8, 1, doc.shipped_line(), align="left")

    # ---- table header: group row (10) + sub row (11) ----
    grp, sub = 10, 11
    _style_table_row(ws, grp, n)
    _style_table_row(ws, sub, n)
    # merge consecutive equal groups on the group row
    i = 0
    while i < n:
        j = i
        g = cols[i].group
        while j + 1 < n and cols[j + 1].group == g and g != "":
            j += 1
        if g:
            _merge(ws, grp, i + 1, grp, j + 1)
            _set(ws, grp, i + 1, g, border=True)
        i = j + 1
    for idx, col in enumerate(cols, start=1):
        _set(ws, sub, idx, col.label, border=True)

    # ---- category / trade-term row (12) ----
    cat = 12
    _style_table_row(ws, cat, n)
    # category text spans the first group's columns
    first_run_end = 1
    while first_run_end < n and cols[first_run_end].group == cols[0].group and cols[0].group:
        first_run_end += 1
    _merge(ws, cat, 1, cat, first_run_end)
    _set(ws, cat, 1, category, border=True)
    if sheet.show_trade_term and trade_term:
        _merge(ws, cat, rcol, cat, n)
        _set(ws, cat, rcol, trade_term, border=True)

    # ---- product rows ----
    row = cat + 1
    for line in doc.lines:
        _style_table_row(ws, row, n)
        for idx, col in enumerate(cols, start=1):
            val = getattr(line, col.key, None)
            if col.key == "cbm" and val is not None:
                val = round(val, 3)
            _set(ws, row, idx, _fmt_num(val), align=col.align, border=True)
        row += 1

    # ---- extra adjustment lines (e.g. FREIGHT DIFFERENCE) ----
    if sheet.show_extras:
        for ex in doc.extra_lines:
            _style_table_row(ws, row, n)
            _set(ws, row, 1, ex.code, border=True)
            if ex.note and n >= 3:
                _merge(ws, row, 2, row, n - 1)
                _set(ws, row, 2, ex.note, border=True)
            _set(ws, row, n, _fmt_num(ex.amount), border=True)
            row += 1

    # ---- total row ----
    _style_table_row(ws, row, n)
    _set(ws, row, 1, "TOTAL", border=True)
    for idx, col in enumerate(cols, start=1):
        if col.key in sheet.total_keys:
            _set(ws, row, idx, _fmt_num(_doc_total(doc, col.key)), border=True)
    row += 1

    # ---- words row ----
    if sheet.words != "none":
        _style_table_row(ws, row, n, align="left")
        _merge(ws, row, 1, row, n)
        text = (ci_total_say(doc.total_amount, cfg.currency)
                if sheet.words == "money" else pl_total_say(int(doc.total_pkgs)))
        _set(ws, row, 1, text, align="left", border=True)
        row += 1

    # ---- custom notes ----
    for note in cfg.notes:
        _style_table_row(ws, row, n, align="left")
        _merge(ws, row, 1, row, n)
        _set(ws, row, 1, note, align="left", border=True)
        row += 1

    # ---- container / seal ----
    for label, value in (
        ("CONTAINER NO. :  ", doc.container_no),
        ("SEAL NO.:  ", doc.seal_no),
    ):
        _style_table_row(ws, row, n, align="left")
        _merge(ws, row, 1, row, n)
        _set(ws, row, 1, f"{label}{value}", align="left", border=True)
        row += 1

    return row


def build_workbook(doc: Document, template: TemplateConfig | None = None) -> Workbook:
    cfg = template or default_template()
    wb = Workbook()
    ci = wb.active
    ci.title = "CI"
    _build_sheet(ci, doc, cfg.ci, cfg)
    pl = wb.create_sheet("PL")
    _build_sheet(pl, doc, cfg.pl, cfg)
    return wb


def generate_bytes(doc: Document, template: TemplateConfig | None = None) -> bytes:
    wb = build_workbook(doc, template)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
