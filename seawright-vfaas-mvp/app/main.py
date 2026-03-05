from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import os, hashlib
from fastapi.responses import FileResponse
from typing import Dict, List, Optional
import uuid
import requests


from .common.schemas import Job
from .modules.geometry.ingest import parse_cad
from .modules.dfm.rules import run_dfm_rules
from .modules.planner.plan import build_route
from .modules.simulator.sim import simulate
from .modules.costing.cost import cost_and_lead
from .modules.inspection.plan import generate_inspection_plan
from .modules.quote.build import build_quote
from .modules.quote.pdf_gen import generate_quote_pdf
from .db import ensure_db, save_job, get_job as db_get_job, list_jobs as db_list_jobs

app = FastAPI(title="Seawright VFaaS MVP", version="0.1.0")
ensure_db()

_CORS_ORIGINS = os.environ.get("VFASS_CORS_ORIGINS", "http://localhost:8501").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS: Dict[str, Job] = {}
for _job in db_list_jobs(limit=500):
    JOBS[_job.job_id] = _job

UPLOAD_DIR = os.environ.get("VFASS_UPLOAD_DIR", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

def _save_upload(filename: str, data: bytes) -> dict:
    # sanitize filename minimally
    base = os.path.basename(filename) if filename else "upload.step"
    # use sha prefix for collision resistance
    sha = hashlib.sha256(data).hexdigest()
    name, ext = os.path.splitext(base)
    stored = f"{name}_{sha[:12]}{ext or ''}"
    path = os.path.join(UPLOAD_DIR, stored)
    with open(path, "wb") as f:
        f.write(data)
    return {
        "original_name": base,
        "stored_name": stored,
        "path": path,
        "bytes": len(data),
        "sha256": sha,
        "content_type": "application/octet-stream",
    }


@app.post("/v1/vfaas/jobs", response_model=Job)
async def create_job(
    customer_id: str = Form(...),
    material: str = Form("Al6061"),
    file: UploadFile = File(...),
    density_override: Optional[float] = Form(None),
    material_class: Optional[str] = Form(None),
    part_category: Optional[str] = Form(None),
):
    data = await file.read()
    job_id = str(uuid.uuid4())

    # 1) persist the upload
    src = _save_upload(file.filename, data)

    # 2) normal flow
    part = parse_cad(
        customer_id=customer_id, material=material, filename=file.filename,
        file_bytes=data, density_override=density_override, material_class=material_class,
        part_category=part_category,
    )
    dfm = run_dfm_rules(part)
    route = build_route(part, dfm)
    sim = simulate(route, part)
    inspection = generate_inspection_plan(route, part)
    costlead = cost_and_lead(route, sim, part)
    quote = build_quote(part_id=part.part_id, costlead=costlead)

    # enrich quote artifacts with helpful analytics + source file
    fill_ratio = 0.0
    if part and (part.block_volume_mm3 or 0):
        fill_ratio = part.part_volume_mm3 / part.block_volume_mm3
    quote.artifacts.update({
        "stock_block_mm": part.block_dims_mm,
        "fill_ratio": round(fill_ratio, 3),
        "bbox_mm": part.bbox_mm,
        "source_file": src,   # <-- record the file metadata
    })

    job = Job(
        job_id=job_id,
        status="QUOTE_READY",
        part=part, dfm=dfm, route=route, sim=sim, inspection=inspection,
        costlead=costlead, quote=quote,
        # source_file=src,   # <-- use this instead if you added the field in schema
    )
    JOBS[job_id] = job
    save_job(job)
    return job

def _get_or_cache(job_id: str):
    """Fetch from in-memory cache, falling back to DB (and backfilling cache)."""
    job = JOBS.get(job_id)
    if not job:
        job = db_get_job(job_id)
        if job:
            JOBS[job_id] = job
    return job

@app.get("/v1/vfaas/jobs/{job_id}", response_model=Job)
async def get_job(job_id: str):
    job = _get_or_cache(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "job not found"})
    return job

@app.post("/v1/vfaas/jobs/{job_id}/rerun", response_model=Job)
async def rerun_job(job_id: str):
    job = _get_or_cache(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "job not found"})
    JOBS[job_id] = job.copy(update={"status": "QUOTE_READY"})
    save_job(JOBS[job_id])
    return JOBS[job_id]

@app.get("/v1/vfaas/jobs/{job_id}/quote.pdf")
async def download_quote_pdf(job_id: str):
    job = _get_or_cache(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "job not found"})
    # guard: ensure the job is complete enough
    if not job.part or not job.quote:
        return JSONResponse(status_code=400, content={"error": "job not ready for quote"})
    try:
        path = generate_quote_pdf(job)
        return FileResponse(path, filename=f"quote_{job_id}.pdf", media_type="application/pdf")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": f"failed to generate PDF: {e}"})
    
@app.get("/v1/vfaas/jobs", response_model=List[Job])
async def list_jobs(limit: int = 25):
    return db_list_jobs(limit=limit)

@app.get("/v1/vfaas/jobs/{job_id}/cad")
async def download_cad(job_id: str):
    job = _get_or_cache(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "job not found"})

    # Pull metadata from artifacts (or from job.source_file if you added it)
    src = None
    if job.quote and job.quote.artifacts:
        src = job.quote.artifacts.get("source_file")
    # if you used job.source_file:
    # src = src or job.source_file

    if not src or not os.path.isfile(src.get("path", "")):
        return JSONResponse(status_code=404, content={"error": "source file not found"})

    stored = src.get("stored_name") or f"{job_id}.step"
    return FileResponse(src["path"], filename=stored, media_type=src.get("content_type", "application/octet-stream"))

@app.get("/health")
async def health():
    status = {
        "vfaas_engine": "ok",
        "step_service": "unknown",
    }
    try:
        r = requests.get("http://localhost:9000/health", timeout=2)
        if r.ok and (r.json() or {}).get("ok"):
            status["step_service"] = "ok"
        else:
            status["step_service"] = f"degraded ({r.status_code})"
    except Exception as e:
        status["step_service"] = f"down ({e.__class__.__name__})"
    return status

