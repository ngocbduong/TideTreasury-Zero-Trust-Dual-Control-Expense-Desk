"""Text that people compare by eye: what may not be in it, and when two spellings mean the same."""

from __future__ import annotations

import re
import unicodedata

# Control, format (direction marks, zero width), surrogate and private characters, line and paragraph separators
_HIDDEN = {"Cc", "Cf", "Cs", "Co", "Zl", "Zp"}
_BLANK_LETTERS = set("\u115f\u1160\u2800\u3164\uffa0")  # drawn as nothing, although they are not spaces
# Capital letters that look the same in Cyrillic and Greek
_LOOKALIKES = str.maketrans(
    "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0423\u0425\u0405\u0406\u0408"
    "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7",
    "ABEKMHOPCTYXSIJ" "ABEZHIKMNOPTYX",
)


def _joins_letters(text: str, i: int) -> bool:
    """Persian, Hindi and related scripts need joiners between letters. Elsewhere these hide something."""
    return text[i] in "\u200c\u200d" and all("\u0600" <= c <= "\u0dff" for c in (text[i - 1 : i] or " ", text[i + 1 : i + 2] or " "))


def _is_hidden(text: str, i: int) -> bool:
    char = text[i]
    return (unicodedata.category(char) in _HIDDEN or char in _BLANK_LETTERS) and not _joins_letters(text, i)


def has_hidden(text: str, allowed: str = "") -> bool:
    return any(_is_hidden(text, i) and c not in allowed for i, c in enumerate(text))


def without_hidden(text: str) -> str:
    """For documents from outside: line breaks and tabs stay, invisible characters go."""
    return "".join(c for i, c in enumerate(text) if c in "\n\r\t\f\v" or not _is_hidden(text, i))


# Forms of a company, which are often left out or written differently
_COMPANY_FORMS = frozenset(
    "LTD LIMITED LLC LLP PLC INC INCORPORATED CORP CORPORATION CO COMPANY GMBH MBH AG KG OHG UG SE SA SAS SARL SRL SPA"
    " BV NV OY AB AS APS PTY PTE JSC TNHH".split()
)


def match_key(text: str) -> str:
    """Letters and digits only, so that spaces, punctuation and lookalikes cannot hide a repeated value.

    Use this one for accounts: it never treats two accounts as one because their characters look similar.
    """
    folded = unicodedata.normalize("NFKC", text).upper().translate(_LOOKALIKES)
    return "".join(c for c in folded if c.isalnum())


def name_key(name: str) -> str:
    """For payees: also ignores accents and the company form, and treats I, L, 1 and O, 0 as the same."""
    # Small L first, because its capital no longer looks like a capital I
    plain = unicodedata.normalize("NFKD", name.replace("l", "I")).replace("\u0111", "d").replace("\u0110", "D")
    plain = "".join(c for c in plain if not unicodedata.combining(c) and c not in ".'\u2019")
    words = re.findall(r"\w+", plain.upper().translate(_LOOKALIKES))
    alike = str.maketrans("L10", "IIO")
    forms = {form.translate(alike) for form in _COMPANY_FORMS}
    folded = [match_key(word).translate(alike) for word in words]
    return "".join(word for word in folded if word not in forms) or "".join(folded)


def reference_key(reference: str) -> str:
    """For invoice numbers: also ignores zeros in front of a number, and treats I, L, 1 and O, 0 as the same."""

    def without_zeros(text: str) -> str:
        return re.sub(r"[0-9]+", lambda digits: digits.group().lstrip("0") or "0", text)

    joined = match_key(without_zeros(unicodedata.normalize("NFKC", reference).replace("l", "I")))
    return without_zeros(joined.translate(str.maketrans("ILO", "110")))
