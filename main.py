import asyncio
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Dict

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pipeline.omr import run_omr
from pipeline.render import render_to_pdf
from pipeline.transpose import transpose_score

import pypdf
import fitz  # pymupdf — bundles its own binaries, no poppler needed

app = FastAPI(title="keychangr")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory job store: job_id -> {"status": str, "message": str}
jobs: Dict[str, dict] = {}

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_PAGES = 10


@app.on_event("startup")
def check_deps():
    try:
        import fitz
        print(f"[keychangr] PyMuPDF {fitz.version[0]} ready.", flush=True)
    except Exception as exc:
        print(f"[WARNING] PyMuPDF not available: {exc}", flush=True)


def get_job_dir(job_id: str) -> Path:
    p = Path(tempfile.gettempdir()) / "sheetshift" / job_id
    p.mkdir(parents=True, exist_ok=True)
    return p


async def _delete_job_dir_after(job_id: str, delay: int = 60):
    await asyncio.sleep(delay)
    job_dir = Path(tempfile.gettempdir()) / "sheetshift" / job_id
    shutil.rmtree(job_dir, ignore_errors=True)


def run_pipeline(job_id: str, pdf_bytes: bytes, target_key: str):
    jobs[job_id]["status"] = "processing"
    jobs[job_id]["message"] = "Starting pipeline…"

    try:
        job_dir = get_job_dir(job_id)
        input_pdf = job_dir / "input.pdf"
        input_pdf.write_bytes(pdf_bytes)

        jobs[job_id]["message"] = "Rasterizing pages…"
        doc = fitz.open(str(input_pdf))
        mat = fitz.Matrix(300 / 72, 300 / 72)  # 300 DPI

        page_pdfs = []
        for i, page in enumerate(doc):
            png_path = str(job_dir / f"page_{i}.png")
            pix = page.get_pixmap(matrix=mat)
            pix.save(png_path)

            jobs[job_id]["message"] = f"Processing page {i + 1}/{len(doc)}…"

            xml_path = run_omr(png_path)
            transposed_xml = transpose_score(xml_path, target_key)
            page_pdf = render_to_pdf(transposed_xml)
            page_pdfs.append(page_pdf)

            # Clean up temp xml files
            for p in (xml_path, transposed_xml):
                try:
                    os.unlink(p)
                except OSError:
                    pass

        jobs[job_id]["message"] = "Merging pages…"
        writer = pypdf.PdfWriter()
        for pdf_path in page_pdfs:
            reader = pypdf.PdfReader(pdf_path)
            for page in reader.pages:
                writer.add_page(page)

        output_pdf = job_dir / "output.pdf"
        with open(output_pdf, "wb") as f:
            writer.write(f)

        for pdf_path in page_pdfs:
            try:
                os.unlink(pdf_path)
            except OSError:
                pass

        jobs[job_id]["status"] = "done"
        jobs[job_id]["message"] = "Ready"

    except Exception as exc:
        jobs[job_id]["status"] = "error"
        jobs[job_id]["message"] = str(exc)


@app.post("/upload")
async def upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    target_key: str = Form(...),
):
    if file.content_type not in ("application/pdf", "application/octet-stream"):
        if not (file.filename or "").lower().endswith(".pdf"):
            raise HTTPException(400, "Only PDF files are accepted.")

    pdf_bytes = await file.read()

    if len(pdf_bytes) > MAX_FILE_SIZE:
        raise HTTPException(400, "File exceeds the 20 MB limit.")

    try:
        reader = pypdf.PdfReader(__import__("io").BytesIO(pdf_bytes))
        page_count = len(reader.pages)
    except Exception:
        raise HTTPException(400, "Could not read PDF file.")

    if page_count > MAX_PAGES:
        raise HTTPException(400, f"PDF has {page_count} pages; maximum is {MAX_PAGES}.")

    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "pending", "message": "Queued"}

    background_tasks.add_task(run_pipeline, job_id, pdf_bytes, target_key)

    return {"job_id": job_id}


@app.get("/status/{job_id}")
def status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Job not found.")
    return jobs[job_id]


@app.get("/download/{job_id}")
async def download(job_id: str, background_tasks: BackgroundTasks):
    if job_id not in jobs:
        raise HTTPException(404, "Job not found.")

    job = jobs[job_id]
    if job["status"] != "done":
        raise HTTPException(400, f"Job is not done (status: {job['status']}).")

    output_pdf = Path(tempfile.gettempdir()) / "sheetshift" / job_id / "output.pdf"
    if not output_pdf.exists():
        raise HTTPException(500, "Output file not found.")

    background_tasks.add_task(_delete_job_dir_after, job_id, 60)

    return FileResponse(
        path=str(output_pdf),
        media_type="application/pdf",
        filename="transposed.pdf",
    )


app.mount("/", StaticFiles(directory="static", html=True), name="static")
