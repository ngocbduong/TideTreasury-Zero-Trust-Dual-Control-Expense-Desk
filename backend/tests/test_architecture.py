"""SOLID, dependency inversion: imports point inwards. Business rules never know about FastAPI, SQLite or OCR."""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
STANDARD_OR_OWN = {
    "domain": {"app.domain"},
    "ports": {"app.domain", "app.ports"},
    "application": {"app.domain", "app.ports", "app.application", "pydantic"},
}
FRAMEWORKS = {"fastapi", "sqlite3", "httpx", "anthropic", "rapidocr", "pypdf", "PIL", "jwt", "cryptography", "pydantic"}


def _imports(path):
    package = ("app", *path.relative_to(APP).parts[:-1])
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            yield ".".join([*base, *([node.module] if node.module else [])])


@pytest.mark.parametrize("layer", STANDARD_OR_OWN)
def test_layer_imports_only_inner_layers(layer):
    allowed = STANDARD_OR_OWN[layer]
    wrong = [
        f"{path.name} imports {name}"
        for path in (APP / layer).glob("*.py")
        for name in _imports(path)
        if name.split(".")[0] in FRAMEWORKS | {"app"}
        and not any(name == a or name.startswith(a + ".") for a in allowed)
    ]
    assert wrong == []
