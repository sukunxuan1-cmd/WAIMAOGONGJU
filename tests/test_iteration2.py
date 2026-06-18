import os

import openpyxl

from app.generator.template_filler import build_workbook
from app.parsers.bl_parser import parse_bl, parse_bl_text
from app.parsers.loading_parser import parse_loading
from app.parsers.merge import merge
from app.parsers.pi_parser import parse_pi
from app.templates_store import Column, TemplateStore

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "samples")
PI = os.path.join(SAMPLES, "PI_VBPGL2026008.xls")
BL = os.path.join(SAMPLES, "BL_PO16543.pdf")
LD = os.path.join(SAMPLES, "LOADING_2026008.xlsx")


def test_seal_alphanumeric():
    bl = parse_bl_text("SHIPPER LOAD\nTCNU2181599/YMAU972936/40HQ\nN/M")
    assert bl.container_no == "TCNU2181599"
    assert bl.seal_no == "YMAU972936"


def test_seal_numeric_still_works():
    bl = parse_bl_text("OOLU8909071/32715308/40HQ")
    assert bl.container_no == "OOLU8909071"
    assert bl.seal_no == "32715308"
    assert bl.container_type == "40HQ"


def test_seal_type_order_swapped():
    # Some B/Ls write container/type/seal instead of container/seal/type.
    bl = parse_bl_text("SHIPPER\nJXLU6250603/40HC/A4251358053\nN/M")
    assert bl.container_no == "JXLU6250603"
    assert bl.container_type == "40HC"
    assert bl.seal_no == "A4251358053"


def test_alpha_seal_classified_as_seal_not_type():
    bl = parse_bl_text("TCNU2181599/YMAU972936/40HQ")
    assert bl.seal_no == "YMAU972936"
    assert bl.container_type == "40HQ"


def test_empty_columns_template_does_not_crash(tmp_path):
    from app.templates_store import TemplateStore
    store = TemplateStore(str(tmp_path))
    cfg = store.get("default")
    cfg.ci.columns = []
    doc = merge(parse_pi(PI), parse_loading(LD), parse_bl(BL))
    wb = build_workbook(doc, cfg)  # must not raise
    assert "CI" in wb.sheetnames


def test_net_weight_is_gross_minus_1000():
    doc = merge(parse_pi(PI), parse_loading(LD), parse_bl(BL), doc_date="2026-6-17")
    assert doc.total_gross_weight == 21689.0
    assert doc.total_net_weight == 20689.0


def test_template_store_seed_and_match(tmp_path):
    store = TemplateStore(str(tmp_path))
    assert store.get("default") is not None
    # default match falls back to "default"
    assert store.match("SOME RANDOM CONSIGNEE") == "default"

    # add a customer-specific template and match by consignee substring
    cfg = store.get("default")
    cfg.id = "viking"
    cfg.name = "Viking"
    cfg.customer_match = ["VIKING"]
    cfg.is_default = False
    store.save(cfg)
    assert store.match("VIKING BUILDING PRODUCTS") == "viking"


def test_template_without_cbm_column(tmp_path):
    store = TemplateStore(str(tmp_path))
    cfg = store.get("default")
    # drop the CBM column from CI
    cfg.ci.columns = [c for c in cfg.ci.columns if c.key != "cbm"]
    cfg.ci.total_keys = [k for k in cfg.ci.total_keys if k != "cbm"]

    doc = merge(parse_pi(PI), parse_loading(LD), parse_bl(BL))
    wb = build_workbook(doc, cfg)
    out = tmp_path / "o.xlsx"
    wb.save(out)
    re = openpyxl.load_workbook(out)
    ci = re["CI"]
    headers = [c.value for row in ci.iter_rows(min_row=11, max_row=11) for c in row]
    assert "M3" not in headers
    assert "USD/PCS" in headers  # other columns remain
