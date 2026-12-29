"""Two small models on this computer, served by Ollama. No key, no cost, and the invoice stays here.

PaddleOCR-VL turns a page into text, and NuExtract3 picks the five values out of that text. Neither can
choose tools, so this adapter makes the two calls of a run for them: read, then draft.
Both can be wrong, which is why RapidOCR reads the page again and the reconciler compares.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Any, Dict, List, Optional, Sequence

import httpx

from app.adapters.rule_based_llm import invoice_text
from app.domain.agent import iban_is_valid
from app.domain.vouching import parse_amount
from app.ports.llm import LlmError, LlmStep, ToolCall, ToolResults, ToolSpec, Turn

# Fixed on purpose: with a free choice, the address or one of Ollama's cloud models could send invoices away
OLLAMA_URL = "http://127.0.0.1:11434"
READER = "hf.co/PaddlePaddle/PaddleOCR-VL-1.8-GGUF"
PICKER = "nuextract3-text"  # made by scripts/get_local_models.cmd
TIMEOUT_SECONDS = 100.0
MAX_CHARS = 7_000  # more would not fit in NUM_CTX, and Ollama cuts without saying so
NUM_CTX = 4096
# Part of NuExtract3 stays on the processor, so that both models fit a 4 GB graphics card together.
# Otherwise each invoice waits a minute while one replaces the other.
PICKER_GPU_LAYERS = 10

_TEMPLATE = {
    "payee": "verbatim-string",
    "iban_or_account": "iban",
    "amount": "verbatim-string",  # as printed: code converts 3.413,92, not the model
    "currency": "currency",
    "invoice_ref": "verbatim-string",
}
_INSTRUCTIONS = (
    "payee is the supplier that issued the invoice and gets the money. "
    "amount is the final total to pay including tax. invoice_ref is the invoice number or reference."
)
_IBAN_SHAPE = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}")


class OllamaLlm:
    reads_pages = True
    runs_on = "local"
    model = "paddleocr-vl-1.8+nuextract3"

    def __init__(self, client: Optional[httpx.Client] = None) -> None:
        # trust_env off: a proxy from the environment must not see the invoices
        self._client = client or httpx.Client(base_url=OLLAMA_URL, timeout=TIMEOUT_SECONDS, trust_env=False)

    def next_step(self, system: str, tools: Sequence[ToolSpec], history: Sequence[Turn]) -> LlmStep:
        last = history[-1]
        if not isinstance(last, ToolResults):
            return LlmStep([ToolCall("read", "read_invoice", {})])
        result = last.results[0]
        if result.is_error:
            return LlmStep([])

        replies = [self._read(page) for page in result.pages]
        text = "\n".join(r["response"] for r in replies) if replies else invoice_text(result)
        if len(text) > MAX_CHARS:
            raise LlmError("This invoice is too long for the local model.")
        replies.append(self._pick(text))

        values = _clean(_json_object(replies[-1]["response"]))
        questions = [f"Please add the {name.replace('_', ' ')}." for name, value in values.items() if value is None]
        draft = {**values, "category": "Operations", "purpose": "Payment of the attached invoice.", "questions": questions}
        return LlmStep(
            [ToolCall("draft", "create_draft", draft)],
            input_tokens=sum(r.get("prompt_eval_count", 0) for r in replies),
            output_tokens=sum(r.get("eval_count", 0) for r in replies),
            served_by=self.model,
        )

    def warm_up(self) -> None:
        """Loads both models once, so that the first invoice does not wait for the disk."""
        for model in (PICKER, READER):
            try:
                self._generate(model, "", 1)
            except LlmError:
                return  # the first invoice reports the problem to the user

    def _read(self, page: bytes) -> Dict[str, Any]:
        return self._generate(READER, "OCR:", 1500, images=[base64.b64encode(page).decode("ascii")])

    def _pick(self, text: str) -> Dict[str, Any]:
        # The invoice must not be able to close its own block and start a new instruction
        document = re.sub(r"[【】]|<\|", " ", text).strip()
        prompt = (
            "<|im_start|>user\n【task】structured\n"
            f"【template_start】{json.dumps(_TEMPLATE, indent=4)}【template_end】\n"
            f"【instructions_start】{_INSTRUCTIONS}【instructions_end】\n"
            f"【document_start】\n{document}\n【document_end】<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        )
        return self._generate(PICKER, prompt, 300, raw=True)

    def _generate(self, model: str, prompt: str, max_tokens: int, **extra: Any) -> Dict[str, Any]:
        options = {"temperature": 0, "num_ctx": NUM_CTX, "num_predict": max_tokens}
        if model == PICKER:
            options["num_gpu"] = PICKER_GPU_LAYERS
        body = {"model": model, "prompt": prompt, "stream": False, "keep_alive": "30m", "options": options, **extra}
        try:
            response = self._client.post("/api/generate", json=body)
        except httpx.TimeoutException as exc:
            raise LlmError("The local model took too long.") from exc
        except httpx.HTTPError as exc:
            raise LlmError("Ollama is not running on this computer.") from exc
        if response.status_code == 404:
            raise LlmError("The local models are not installed. Run scripts\\get_local_models.cmd.")
        if response.status_code != 200:
            raise LlmError(f"The local model returned an error ({response.status_code}).")
        return response.json()


def _json_object(text: str) -> Dict[str, Any]:
    try:
        found = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except ValueError as exc:
        raise LlmError("The local model could not read this invoice.") from exc
    return found if isinstance(found, dict) else {}


def _clean(found: Dict[str, Any]) -> Dict[str, Any]:
    """Drops values that cannot be right. A gap is visible to the employee; a plausible wrong value is not."""
    raw = {name: str(found.get(name) or "").strip() or None for name in _TEMPLATE}
    account = raw["iban_or_account"]
    if account:
        compact = re.sub(r"\s", "", account).upper()
        if _IBAN_SHAPE.fullmatch(compact):
            account = compact if iban_is_valid(compact) else None  # a digit was lost
    currency = (raw["currency"] or "").upper()
    return {
        "payee": raw["payee"][:120] if raw["payee"] else None,
        "iban_or_account": account if account and 4 <= len(account) <= 64 else None,
        "amount": _amount(raw["amount"]),
        "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else None,
        "invoice_ref": raw["invoice_ref"][:80] if raw["invoice_ref"] else None,
    }


def _amount(printed: Optional[str]) -> Optional[float]:
    numbers: List[str] = re.findall(r"\d[\d.,'\s]*\d|\d", printed or "")
    amount = parse_amount(numbers[0].replace("'", "")) if len(numbers) == 1 else None
    return amount if amount and amount > 0 else None
