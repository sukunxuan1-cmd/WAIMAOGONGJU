import os

import openpyxl

from app.generator.template_filler import build_workbook
from app.models import ExtraLine
from app.parsers.bl_parser import parse_bl
from app.parsers.loading_parser import parse_loading
from app.parsers.merge import merge
from app.parsers.pi_parser import parse_pi

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "samples")
PI = os.path.join(SAMPLES, "PI_VBPGL2026008.xls")
BL = os.path.join(SAMPLES, "BL_PO16543.pdf")
LD = os.path.join(SAMPLES, "LOADING_2026008.xlsx")


def build_doc():
    return merge(parse_pi(PI), parse_loading(LD), parse_bl(BL), doc_date="2026-6-17")


def test_pi_parser():
    pi = parse_pi(PI)
    assert pi.po_no == "16543"
    assert pi.pi_no == "VBPGL2026008"
    assert [p.code for p in pi.products] == ["WM106", "WM126"]
    wm106 = pi.products[0]
    assert wm106.pcs == 22000
    assert wm106.unit_price == 1.176
    assert wm106.amount == 25872


def test_loading_parser():
    ld = parse_loading(LD)
    assert round(ld.cbm_for("WM106"), 3) == 22.361
    assert round(ld.cbm_for("WM126"), 3) == 16.776


def test_bl_parser():
    bl = parse_bl(BL)
    assert bl.container_no == "OOLU8909071"
    assert bl.seal_no == "32715308"
    assert bl.gross_weight == 21689.0
    assert "AMERICAN WOOD SOLUTIONS CORPORATION" in bl.consignee_name


def test_merge_totals():
    doc = build_doc()
    assert doc.po_no == "16543"
    assert doc.pi_no == "VBPGL2026008"
    assert doc.container_no == "OOLU8909071"
    assert doc.total_pkgs == 18
    assert doc.total_pcs == 43120
    assert doc.total_amount == 46147.2  # before manual freight-difference line


def test_freight_difference_line():
    doc = build_doc()
    doc.extra_lines.append(ExtraLine(code="FREIGHT DIFFERENCE", note="$3300-$3200", amount=100))
    assert doc.total_amount == 46247.2


def test_generate_workbook(tmp_path):
    doc = build_doc()
    doc.extra_lines.append(ExtraLine(code="FREIGHT DIFFERENCE", note="$3300-$3200", amount=100))
    doc.total_gross_weight = 21768
    wb = build_workbook(doc)
    assert wb.sheetnames == ["CI", "PL"]

    out = tmp_path / "out.xlsx"
    wb.save(out)
    re = openpyxl.load_workbook(out)
    ci_text = "\n".join(str(c.value) for row in re["CI"].iter_rows() for c in row if c.value)
    assert "OOLU8909071" in ci_text
    assert "FORTY-SIX THOUSAND TWO HUNDRED AND FORTY-SEVEN AND TWENTY CENTS ONLY." in ci_text
    pl_text = "\n".join(str(c.value) for row in re["PL"].iter_rows() for c in row if c.value)
    assert "TOTAL SAYS EIGHTEEN PACKAGES." in pl_text
    assert "32715308" in pl_text
