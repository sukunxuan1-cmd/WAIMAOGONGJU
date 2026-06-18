"""FastAPI app: upload PI + B/L + loading detail -> editable preview -> download CI&PL."""
from __future__ import annotations

import os
import tempfile

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.generator.template_filler import generate_bytes
from app.models import Document
from app.parsers.bl_parser import parse_bl
from app.parsers.loading_parser import parse_loading
from app.parsers.merge import merge
from app.parsers.pi_parser import parse_pi

app = FastAPI(title="CI & PL Generator")

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web")


def _save_temp(upload: UploadFile, suffix: str) -> str:
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(upload.file.read())
    return path


def _doc_to_dict(doc: Document) -> dict:
    data = doc.model_dump()
    # include computed totals for the preview UI
    data["total_pkgs"] = doc.total_pkgs
    data["total_pcs"] = doc.total_pcs
    data["total_cbm"] = doc.total_cbm
    data["total_amount"] = doc.total_amount
    return data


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
        doc = merge(pi_data, ld_data, bl_data)
    except Exception as exc:  # surface parse failures to the UI
        raise HTTPException(status_code=422, detail=f"解析失败：{exc}") from exc
    finally:
        for p in (pi_path, bl_path, ld_path):
            try:
                os.remove(p)
            except OSError:
                pass
    return JSONResponse(_doc_to_dict(doc))


@app.post("/api/generate")
async def generate(doc: Document):
    content = generate_bytes(doc)
    fname = f"CI_PL_{doc.pi_no or 'document'}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/")
async def index():
    return FileResponse(os.path.join(WEB_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
