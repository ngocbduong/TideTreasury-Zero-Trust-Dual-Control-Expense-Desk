"""Local Zero-LLM OCR Text & Bounding-Box Extraction Adapter (RapidOCR -> Tesseract -> Direct Text/PDF).

Runs 100% on-premise with zero external cloud/LLM API calls.
Returns normalized bounding boxes [x, y, w, h] + OCR confidence for DataSnipper-style visual snipping.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import List, Tuple

from app.domain.vouching import OcrTextBox, synthetic_boxes_from_text

ALLOWED_DOC_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".pdf", ".txt"}
MAX_DOC_BYTES = 20 * 1024 * 1024  # 20 MB


class OcrExtractionError(ValueError):
    """Raised when document OCR cannot extract text or format is unsupported."""


def _image_dimensions(raw_bytes: bytes) -> Tuple[float, float]:
    try:
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(raw_bytes)) as img:
            return float(img.width or 1000), float(img.height or 1000)
    except Exception:
        return 1000.0, 1000.0


class LocalOcrAdapter:
    """Tries local RapidOCR (ONNX with polygons), Tesseract, or direct text extraction for .txt/.pdf."""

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

                reader = PdfReader(io.BytesIO(raw_bytes))
                txt = "\n".join(page.extract_text() or "" for page in reader.pages)
                if txt.strip():
                    return txt, synthetic_boxes_from_text(txt), "local-pypdf"
            except ImportError:
                pass
            decoded = raw_bytes.decode("latin-1", errors="ignore")
            if "Total" in decoded or "Invoice" in decoded:
                return decoded, synthetic_boxes_from_text(decoded), "pdf-text-fallback"
            raise OcrExtractionError(
                "Scanned PDF requires pypdf or rapidocr-onnxruntime installed locally."
            )

        # Image OCR: 1) RapidOCR ONNX (returns 4-point polygon bbox + confidence!)
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore

            img_w, img_h = _image_dimensions(raw_bytes)
            ocr = RapidOCR()
            result, _ = ocr(raw_bytes)
            if result:
                boxes: List[OcrTextBox] = []
                lines: List[str] = []
                for item in result:
                    if len(item) < 3:
                        continue
                    poly, line_txt, conf = item[0], str(item[1]), float(item[2])
                    xs = [p[0] for p in poly]
                    ys = [p[1] for p in poly]
                    x0, y0 = max(0.0, min(xs) / img_w), max(0.0, min(ys) / img_h)
                    x1, y1 = min(1.0, max(xs) / img_w), min(1.0, max(ys) / img_h)
                    boxes.append(
                        OcrTextBox(
                            text=line_txt,
                            bbox=[round(x0, 4), round(y0, 4), round(max(0.02, x1 - x0), 4), round(max(0.02, y1 - y0), 4)],
                            confidence=round(conf, 3),
                        )
                    )
                    lines.append(line_txt)
                return "\n".join(lines), boxes, "local-rapidocr-onnx"
        except ImportError:
            pass

        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            img = Image.open(io.BytesIO(raw_bytes))
            txt = pytesseract.image_to_string(img)
            return txt, synthetic_boxes_from_text(txt), "local-tesseract"
        except ImportError:
            pass

        raise OcrExtractionError(
            "Image OCR engine not installed locally. Install 'rapidocr-onnxruntime' "
            "(pip install rapidocr-onnxruntime) or upload a text-based .pdf / .txt invoice."
        )
