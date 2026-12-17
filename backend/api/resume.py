import asyncio
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status

from backend.core.config import get_settings
from backend.core.rate_limit import rate_limit
from backend.core.security import get_current_user
from backend.database.models import UserModel
from backend.services.resume_service import parse_resume_bytes

router = APIRouter()

ALLOWED_EXTENSIONS = {"pdf", "txt", "md"}


def _validate_file_signature(content: bytes, filename: str) -> None:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Upload a PDF, TXT, or MD resume.",
        )

    if ext == "pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file signature.",
            )
    else:
        if b"\x00" in content[:4096]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Binary content detected inside text resume upload.",
            )


@router.post("/resume/parse", dependencies=[Depends(rate_limit(strict=True))])
@router.post("/resume/parse/", dependencies=[Depends(rate_limit(strict=True))])
@router.post("/parse", dependencies=[Depends(rate_limit(strict=True))])
@router.post("/parse/", dependencies=[Depends(rate_limit(strict=True))])
async def parse_resume(
    file: UploadFile = File(...),
    current_user: UserModel = Depends(get_current_user),
):
    """
    Streams an uploaded resume (PDF, TXT, MD) into memory up to MAX_RESUME_BYTES,
    validates its magic signature, extracts skills in a worker thread, and discards raw bytes.
    """
    settings = get_settings()
    max_bytes = settings.MAX_RESUME_BYTES
    filename = file.filename or "resume.pdf"

    chunks = []
    total_bytes = 0
    try:
        while True:
            chunk = await file.read(65536)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Resume exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
                )
            chunks.append(chunk)
    finally:
        await file.close()

    if total_bytes == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    content = b"".join(chunks)
    del chunks

    _validate_file_signature(content, filename)

    try:
        result = await asyncio.to_thread(parse_resume_bytes, content, filename)
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse resume: {exc}")
    finally:
        del content
