"""FastAPI app: upload PI + B/L + loading detail -> editable preview -> download CI&PL.

Supports per-customer layout templates (configured in the web UI, auto-matched by
consignee, manually switchable).
"""
from __future__ import annotations

import os
import tempfile

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.generator.template_filler import generate_bytes
from app.models import Document
from app.parsers.bl_parser import parse_bl
from app.parsers.loading_parser import parse_loading
from app.parsers.merge import merge
from app.parsers.pi_parser import parse_pi
from app.templates_store import TemplateConfig, TemplateStore

app = FastAPI(title="CI & PL Generator")

ROOT = os.path.dirname(os.path.dirname(__file__))
WEB_DIR = os.path.join(ROOT, "web")
store = TemplateStore(os.path.join(ROOT, "data", "templates"))


def _save_temp(upload: UploadFile, suffix: str) -> str:
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(upload.file.read())
    return path


def _doc_to_dict(doc: Document) -> dict:
    data = doc.model_dump()
    data["total_pkgs"] = doc.total_pkgs
    data["total_pcs"] = doc.total_pcs
    data["total_cbm"] = doc.total_cbm
    data["total_amount"] = doc.total_amount
    return data


# --------------------------- upload / generate --------------------------- #
@app.post("/api/upload")
async def upload(
    pi: UploadFile = File(...),
    bl: UploadFile = File(...),
    loading: UploadFile = File(...),
):
    pi_path = _save_temp(pi, os.path.splitext(pi.filename or "")[1] or ".xls")
    bl_path = _save_temp(bl, ".pdf")
    ld_path = _save_temp(loading, os.path.splitext(loading.filename or "")[1] or ".xlsx")
    try:
        pi_data = parse_pi(pi_path)
        ld_data = parse_loading(ld_path)
        bl_data = parse_bl(bl_path)
        matched = store.match(bl_data.consignee_name)
        cfg = store.get(matched)
        doc = merge(pi_data, ld_data, bl_data, net_offset=cfg.net_offset if cfg else 1000)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"解析失败：{exc}") from exc
    finally:
        for p in (pi_path, bl_path, ld_path):
            try:
                os.remove(p)
            except OSError:
                pass
    payload = _doc_to_dict(doc)
    payload["matched_template_id"] = matched
    return JSONResponse(payload)


@app.post("/api/generate")
async def generate(payload: dict = Body(...)):
    # Accept both {doc, template_id} (current UI) and a raw Document body
    # (older cached UI) so a stale browser cache can't break generation.
    if isinstance(payload, dict) and "doc" in payload:
        doc_data = payload.get("doc") or {}
        template_id = payload.get("template_id") or "default"
    else:
        doc_data = payload
        template_id = "default"
    try:
        doc = Document(**doc_data)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"数据有误：{exc}") from exc

    template = store.get(template_id) or store.get("default")
    try:
        content = generate_bytes(doc, template)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"生成失败：{exc}") from exc
    fname = f"CI_PL_{doc.pi_no or 'document'}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ------------------------------ templates -------------------------------- #
@app.get("/api/templates")
async def list_templates():
    return [
        {"id": t.id, "name": t.name, "customer_match": t.customer_match,
         "is_default": t.is_default}
        for t in store.list()
    ]


@app.get("/api/templates/{tid}")
async def get_template(tid: str):
    t = store.get(tid)
    if not t:
        raise HTTPException(status_code=404, detail="模板不存在")
    return t.model_dump()


@app.post("/api/templates")
async def create_template(cfg: TemplateConfig):
    if store.get(cfg.id):
        raise HTTPException(status_code=409, detail="模板 id 已存在")
    return store.save(cfg).model_dump()


@app.put("/api/templates/{tid}")
async def update_template(tid: str, cfg: TemplateConfig):
    cfg.id = tid
    return store.save(cfg).model_dump()


@app.delete("/api/templates/{tid}")
async def delete_template(tid: str):
    if not store.delete(tid):
        raise HTTPException(status_code=400, detail="默认模板不可删除或不存在")
    return {"ok": True}


# -------------------------------- static --------------------------------- #
@app.get("/")
async def index():
    return FileResponse(os.path.join(WEB_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
