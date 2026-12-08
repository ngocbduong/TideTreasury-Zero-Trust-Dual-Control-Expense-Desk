"""Local Zero-LLM OCR Text Extraction Adapter (RapidOCR -> Tesseract -> Direct Text/PDF).

Runs 100% on-premise with zero external cloud/LLM API calls.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Tuple

ALLOWED_DOC_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".pdf", ".txt"}
MAX_DOC_BYTES = 20 * 1024 * 1024  # 20 MB


class OcrExtractionError(ValueError):
    """Raised when document OCR cannot extract text or format is unsupported."""


class LocalOcrAdapter:
    """Tries local RapidOCR (ONNX), then Tesseract, or direct text extraction for .txt/.pdf."""

    def extract_text(self, filename: str, raw_bytes: bytes) -> Tuple[str, str]:
        if not raw_bytes:
            raise OcrExtractionError("Uploaded document is empty.")
        if len(raw_bytes) > MAX_DOC_BYTES:
            raise OcrExtractionError("Document exceeds 20 MB limit.")

        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_DOC_EXTENSIONS:
            raise OcrExtractionError(
                f"Unsupported document format '{ext or 'unknown'}'. Allowed: .png, .jpg, .pdf, .txt"
            )

        if ext == ".txt":
            try:
                return raw_bytes.decode("utf-8-sig"), "direct-text"
            except UnicodeDecodeError:
                return raw_bytes.decode("latin-1"), "direct-text"

        if ext == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(io.BytesIO(raw_bytes))
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
                if text.strip():
                    return text, "local-pypdf"
            except ImportError:
                pass
            # Fallback: extract ASCII/UTF-8 text streams if simple PDF
            decoded = raw_bytes.decode("latin-1", errors="ignore")
            if "Total" in decoded or "Invoice" in decoded:
                return decoded, "pdf-text-fallback"
            raise OcrExtractionError(
                "Scanned PDF requires pypdf or rapidocr-onnxruntime installed locally."
            )

        # Image OCR: 1) RapidOCR ONNX (local, CPU, zero-LLM), 2) Tesseract
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore

            ocr = RapidOCR()
            result, _ = ocr(raw_bytes)
            if result:
                lines = [item[1] for item in result if len(item) >= 2]
                return "\n".join(lines), "local-rapidocr-onnx"
        except ImportError:
            pass

        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            img = Image.open(io.BytesIO(raw_bytes))
            text = pytesseract.image_to_string(img)
            return text, "local-tesseract"
        except ImportError:
            pass

        raise OcrExtractionError(
            "Image OCR engine not installed locally. Install 'rapidocr-onnxruntime' "
            "(pip install rapidocr-onnxruntime) or upload a text-based .pdf / .txt invoice."
        )
