from pathlib import Path
from uuid import uuid4
import re

import fitz
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

APP_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = APP_DIR / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = 30 * 1024 * 1024

app = FastAPI(
    title="AI Learning Studio API",
    version="0.1.0",
    description="Local-first PDF-to-learning application API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)
    return cleaned[:100] or "document.pdf"


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "AI Learning Studio", "version": "0.1.0"}


@app.post("/api/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds the 30 MB upload limit.")

    document_id = str(uuid4())
    stored_name = f"{document_id}_{safe_filename(file.filename)}"
    destination = STORAGE_DIR / stored_name
    destination.write_bytes(content)

    try:
        pdf = fitz.open(stream=content, filetype="pdf")
        pages = []
        for page_number, page in enumerate(pdf, start=1):
            pages.append({
                "page_number": page_number,
                "text": page.get_text("text").strip()
            })
        metadata = pdf.metadata or {}
        page_count = pdf.page_count
        pdf.close()
    except Exception:
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status_code=422,
            detail="This PDF could not be read. It may be damaged, encrypted, or image-only."
        )

    extracted_chars = sum(len(page["text"]) for page in pages)
    return {
        "document_id": document_id,
        "filename": file.filename,
        "page_count": page_count,
        "extracted_characters": extracted_chars,
        "metadata": {
            "title": metadata.get("title") or "",
            "author": metadata.get("author") or "",
        },
        "pages": pages,
        "note": (
            "No selectable text was found. This may be a scanned PDF; OCR support "
            "will be added in a later milestone."
            if extracted_chars == 0 else None
        ),
    }
