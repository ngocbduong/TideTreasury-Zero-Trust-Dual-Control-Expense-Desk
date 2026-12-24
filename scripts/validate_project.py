"""Standalone project check. Needs only Python and a checkout: python scripts/validate_project.py"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = [
    "README.md",
    "index.html",
    "src/App.jsx",
    "src/navigation.js",
    "backend/requirements.txt",
    "backend/app/adapters/http_api.py",
]
JSON_FILES = {
    "package.json": {"name", "scripts", "dependencies"},
    "src/models/actors.json": {"committee", "operators", "rogueActor"},
    "src/models/demoExpenses.json": set(),
}
# Personal workspace files and secrets that must never be committed
LOCAL_ONLY = ["AGENTS.md", "GEMINI.md", ".agents", ".env", "*.db", "scripts/validate_harness.py"]


def find_errors() -> list[str]:
    errors = [f"Missing file: {name}" for name in REQUIRED_FILES if not (ROOT / name).is_file()]

    for name, required_keys in JSON_FILES.items():
        try:
            data = json.loads((ROOT / name).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"Cannot read {name}: {exc}")
            continue
        missing = {key for key in required_keys if key not in data}
        if missing:
            errors.append(f"{name} lacks: {', '.join(sorted(missing))}")

    # A downloaded ZIP has no git data, so there is nothing to check there
    if (ROOT / ".git").exists():
        result = subprocess.run(
            ["git", "ls-files", "--", *LOCAL_ONLY], cwd=ROOT, capture_output=True, text=True, check=True
        )
        errors += [f"Local-only file is tracked by git: {name}" for name in result.stdout.splitlines()]

    return errors


if __name__ == "__main__":
    problems = find_errors()
    for problem in problems:
        print(f"  - {problem}")
    print("Project check failed." if problems else "Project check passed.")
    sys.exit(bool(problems))
