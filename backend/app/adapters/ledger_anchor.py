"""Notes the newest audit entry in a file outside the database, one line per change, oldest first.

Database access alone is then not enough to delete the newest entries unnoticed. Someone who can also write this
file can still do it, so keep it where the database administrator cannot write (LEDGER_ANCHOR).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import BinaryIO

from app.domain.ledger import LedgerAnchor

_LINE = re.compile(rb"(\d+) ((?:v2:)?[0-9a-f]{64})")
_TAIL_BYTES = 8192  # some fifty lines: two processes may note their entries in the wrong order


class AnchorFile:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.is_file()

    def create(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch()

    def open(self) -> BinaryIO:
        """Never creates the file: if it disappeared, that must be noticed."""
        file = open(self.path, "r+b")
        file.seek(0, os.SEEK_END)
        return file

    @staticmethod
    def write(file: BinaryIO, anchor: LedgerAnchor) -> None:
        # The line break in front ends a line that was cut off when the computer stopped
        file.write(f"\n{anchor.seq_id} {anchor.entry_hash}\n".encode())
        file.flush()
        os.fsync(file.fileno())

    def read(self) -> LedgerAnchor:
        try:
            with open(self.path, "rb") as file:
                size = file.seek(0, os.SEEK_END)
                file.seek(max(0, size - _TAIL_BYTES))
                lines = file.read().split(b"\n")
        except OSError:
            return LedgerAnchor(-1)
        if size == 0:
            return LedgerAnchor(0)
        # The first piece may start in the middle of a line. Cut-off lines do not match
        noted = [LedgerAnchor(int(m[1]), m[2].decode()) for m in map(_LINE.fullmatch, lines[1:]) if m]
        return max(noted, key=lambda a: a.seq_id, default=LedgerAnchor(-1))
