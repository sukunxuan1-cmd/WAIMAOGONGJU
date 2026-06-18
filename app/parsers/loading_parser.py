"""Parse the loading detail (装柜明细 / 下单明细) .xlsx.

We need the CBM (总立方数) per product model (型号), keyed so it can be joined
onto the PI price rows by product CODE.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict

import openpyxl


@dataclass
class LoadingItem:
    code: str            # 型号, e.g. WM106
    cbm: float = 0       # 总立方数
    pkgs: float = 0      # 包数
    pcs: float = 0       # 总片数
    gross_weight: float = 0  # 毛重 (secondary; B/L is authoritative)


@dataclass
class LoadingData:
    items: Dict[str, LoadingItem] = field(default_factory=dict)

    def cbm_for(self, code: str) -> float:
        it = self.items.get(code.strip().upper())
        return it.cbm if it else 0.0


def _num(v) -> float:
    if v in ("", None):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


# Header labels we care about -> attribute name.
_WANTED = {
    "型号": "code",
    "总立方数": "cbm",
    "包数": "pkgs",
    "总片数": "pcs",
    "毛重": "gross_weight",
}


def _find_sheet(wb):
    for name in ("下单明细", "装柜明细"):
        if name in wb.sheetnames:
            return wb[name]
    return wb.worksheets[0]


def parse_loading(path: str) -> LoadingData:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = _find_sheet(wb)

    # Find the header row that contains 型号 and 总立方数, mapping label -> column.
    colmap: Dict[str, int] = {}
    header_row = None
    for r in range(1, min(ws.max_row, 15) + 1):
        found = {}
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if isinstance(v, str):
                key = v.replace("\n", "").strip()
                if key in _WANTED:
                    found[_WANTED[key]] = c
        if "code" in found and "cbm" in found:
            colmap = found
            header_row = r
            break

    data = LoadingData()
    if header_row is None:
        return data

    for r in range(header_row + 1, ws.max_row + 1):
        code = ws.cell(r, colmap["code"]).value
        if not isinstance(code, str) or not code.strip():
            continue
        code = code.strip()
        item = LoadingItem(
            code=code,
            cbm=_num(ws.cell(r, colmap["cbm"]).value) if "cbm" in colmap else 0,
            pkgs=_num(ws.cell(r, colmap["pkgs"]).value) if "pkgs" in colmap else 0,
            pcs=_num(ws.cell(r, colmap["pcs"]).value) if "pcs" in colmap else 0,
            gross_weight=_num(ws.cell(r, colmap["gross_weight"]).value) if "gross_weight" in colmap else 0,
        )
        data.items[code.upper()] = item

    return data
