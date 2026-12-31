"""Local Zero-LLM OCR Text & Bounding-Box Extraction Adapter (RapidOCR -> Tesseract -> Direct Text/PDF).

Runs 100% on-premise with zero external cloud/LLM API calls.
Returns normalized bounding boxes [x, y, w, h] + OCR confidence for DataSnipper-style visual snipping.
"""

from __future__ import annotations

import io
import threading
from pathlib import Path
from typing import Any, List, Tuple

from app.domain.vouching import OcrTextBox, synthetic_boxes_from_text

ALLOWED_DOC_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".pdf", ".txt"}
MAX_DOC_BYTES = 20 * 1024 * 1024  # 20 MB


class OcrExtractionError(ValueError):
    """Raised when document OCR cannot extract text or format is unsupported."""


MAX_PAGES = 3
OCR_PAGE_SIDE = 1600  # pixels, enough for small print
MODEL_PAGE_SIDE = 1100  # a vision model's time grows faster than the page


def _jpeg(image, side: int) -> bytes:
    image = image.convert("RGB")
    image.thumbnail((side, side))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    return out.getvalue()


def _pdf_pages(raw_bytes: bytes, side: int = OCR_PAGE_SIDE) -> Tuple[bytes, ...]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise OcrExtractionError("Scanned PDF needs pypdfium2. Install backend/requirements.txt.") from exc
    try:
        document = pdfium.PdfDocument(raw_bytes)
        try:
            if len(document) > MAX_PAGES:
                raise OcrExtractionError(f"This PDF has more than {MAX_PAGES} pages.")
            return tuple(
                _jpeg(page.render(scale=side / max(page.get_size())).to_pil(), side) for page in document
            )
        finally:
            document.close()
    except pdfium.PdfiumError as exc:
        raise OcrExtractionError("This PDF cannot be opened.") from exc


def _picture_page(raw_bytes: bytes, side: int = OCR_PAGE_SIDE) -> bytes:
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(raw_bytes)) as image:
            return _jpeg(ImageOps.exif_transpose(image), side)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise OcrExtractionError("This picture cannot be opened.") from exc


def _rows(boxes: List[OcrTextBox]) -> str:
    """Joins boxes on the same height, so that a label and its value end up on one line."""
    rows: List[List[OcrTextBox]] = []
    for box in sorted(boxes, key=lambda b: b.bbox[1] + b.bbox[3] / 2):
        middle = box.bbox[1] + box.bbox[3] / 2
        last = rows[-1][-1] if rows else None
        if last and middle - (last.bbox[1] + last.bbox[3] / 2) < min(box.bbox[3], last.bbox[3]) / 2:
            rows[-1].append(box)
        else:
            rows.append([box])
    return "\n".join("  ".join(b.text for b in sorted(row, key=lambda b: b.bbox[0])) for row in rows)


class LocalOcrAdapter:
    """Text from .txt and digital .pdf directly; from pictures and scanned .pdf with RapidOCR, else Tesseract."""

    _engine: Any = None
    _engine_lock = threading.Lock()  # one engine for the process: loading it takes about a second

    def page_images(self, filename: str, raw_bytes: bytes) -> Tuple[bytes, ...]:
        """The pages as JPEG, for a model that looks at the document. Empty for plain text."""
        ext = Path(filename or "").suffix.lower()
        if ext == ".pdf":
            return _pdf_pages(raw_bytes, MODEL_PAGE_SIDE)
        return () if ext == ".txt" else (_picture_page(raw_bytes, MODEL_PAGE_SIDE),)

    def extract_text(self, filename: str, raw_bytes: bytes) -> Tuple[str, str]:
        text, _, engine = self.extract_with_boxes(filename, raw_bytes)
        return text, engine

    def extract_with_boxes(self, filename: str, raw_bytes: bytes) -> Tuple[str, List[OcrTextBox], str]:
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
                txt = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                txt = raw_bytes.decode("latin-1")
            return txt, synthetic_boxes_from_text(txt), "direct-text"

        if ext == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore
                from pypdf.errors import PyPdfError
            except ImportError:
                return self._read_pages(_pdf_pages(raw_bytes))
            try:
                reader = PdfReader(io.BytesIO(raw_bytes))
                txt = "\n".join(page.extract_text() or "" for page in reader.pages)
                if txt.strip():
                    return txt, synthetic_boxes_from_text(txt), "local-pypdf"
            except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
                pass  # damaged for this reader; the page reader below gives the final answer
            decoded = raw_bytes.decode("latin-1", errors="ignore")
            if not raw_bytes.lstrip().startswith(b"%PDF") and ("Total" in decoded or "Invoice" in decoded):
                return decoded, synthetic_boxes_from_text(decoded), "pdf-text-fallback"
            return self._read_pages(_pdf_pages(raw_bytes))

        return self._read_pages((_picture_page(raw_bytes),))

    def _read_pages(self, pages: Tuple[bytes, ...]) -> Tuple[str, List[OcrTextBox], str]:
        try:
            from rapidocr import RapidOCR
        except ImportError:
            return self._read_with_tesseract(pages)

        texts: List[str] = []
        boxes: List[OcrTextBox] = []
        for number, page in enumerate(pages):
            from PIL import Image

            with Image.open(io.BytesIO(page)) as image:
                width, height = image.size
            with self._engine_lock:
                if LocalOcrAdapter._engine is None:
                    LocalOcrAdapter._engine = RapidOCR(params={"Global.log_level": "warning"})
                result = LocalOcrAdapter._engine(page)
            found = []
            lines = [] if result.boxes is None else zip(result.boxes, result.txts, result.scores)
            for polygon, line, confidence in lines:
                xs, ys = [float(p[0]) for p in polygon], [float(p[1]) for p in polygon]
                x0, y0 = max(0.0, min(xs) / width), max(0.0, min(ys) / height)
                x1, y1 = min(1.0, max(xs) / width), min(1.0, max(ys) / height)
                found.append(OcrTextBox(str(line), [x0, y0, x1 - x0, y1 - y0], round(float(confidence), 3)))
            texts.append(_rows(found))
            # Several pages share one 0..1 height, stacked from top to bottom
            boxes += [
                OcrTextBox(
                    b.text,
                    [
                        round(b.bbox[0], 4),
                        round((number + b.bbox[1]) / len(pages), 4),
                        round(max(0.02, b.bbox[2]), 4),
                        round(max(0.02, b.bbox[3]) / len(pages), 4),
                    ],
                    b.confidence,
                )
                for b in found
            ]
        return "\n".join(texts), boxes, "local-rapidocr-onnx"

    @staticmethod
    def _read_with_tesseract(pages: Tuple[bytes, ...]) -> Tuple[str, List[OcrTextBox], str]:
        try:
            import pytesseract  # type: ignore
            from PIL import Image
        except ImportError as exc:
            raise OcrExtractionError(
                "No OCR engine is installed. Install backend/requirements.txt, or upload a text .pdf or .txt."
            ) from exc
        text = "\n".join(pytesseract.image_to_string(Image.open(io.BytesIO(page))) for page in pages)
        return text, synthetic_boxes_from_text(text), "local-tesseract"
