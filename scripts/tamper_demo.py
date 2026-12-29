"""Demo: plays a database administrator who redirects a payment. Use it only on a demo database.

    python scripts/tamper_demo.py backend/demo.db          changes the account of the newest open request, signed ones first
    python scripts/tamper_demo.py backend/demo.db --undo   puts the original account back
"""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ATTACKER_ACCOUNT = "GB33BUKB20201555555555"


def main() -> None:
    db = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if db is None or not db.is_file():
        sys.exit(__doc__)
    saved = db.with_name(db.name + ".tamper.json")
    with closing(sqlite3.connect(db)) as conn, conn:
        if "--undo" in sys.argv:
            if not saved.is_file():
                sys.exit("Nothing to undo.")
            expense_id, account = json.loads(saved.read_text(encoding="utf-8"))
            conn.execute("UPDATE expenses SET iban_or_account = ? WHERE id = ?", (account, expense_id))
        else:
            if saved.is_file():
                sys.exit("Already changed. Run it with --undo first.")
            row = conn.execute(
                "SELECT id, iban_or_account FROM expenses WHERE status NOT IN ('DISBURSED', 'REJECTED', 'BLOCKED')"
                " ORDER BY signatures_json = '[]', created_at DESC LIMIT 1"
            ).fetchone()
            if row is None:
                sys.exit("There is no open request.")
            expense_id, account = row
            saved.write_text(json.dumps(row), encoding="utf-8")
            conn.execute("UPDATE expenses SET iban_or_account = ? WHERE id = ?", (ATTACKER_ACCOUNT, expense_id))
            print(f"{account} -> {ATTACKER_ACCOUNT}")
    if "--undo" in sys.argv:
        saved.unlink()
    print(f"{expense_id} updated. Reload the page.")


if __name__ == "__main__":
    main()
