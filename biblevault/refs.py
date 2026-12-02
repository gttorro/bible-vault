"""Bibelstellen erkennen ("Joh 3,16", "1. Mose 1", "Psalm 23,1-4") und Bereiche (Scopes)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .books import BY_NR, find_book

REF_RE = re.compile(
    r"(?<![\w\[|#/])"
    r"((?:[1-5]\.?\s?)?[A-ZÄÖÜ][A-Za-zäöüß]+\.?)"  # Buch
    r"\s?(\d{1,3})"  # Kapitel
    r"(?:\s?[,:]\s?(\d{1,3})(?:\s?[-–]\s?(\d{1,3}))?)?"  # Vers(e)
    r"(?![\w])"
)


@dataclass(frozen=True)
class Ref:
    book: int
    chapter: int
    verse: int | None = None
    verse_end: int | None = None

    def label(self, lang: str) -> str:
        b = BY_NR[self.book]
        s = f"{b.abbr(lang)} {self.chapter}"
        if self.verse:
            s += f",{self.verse}" if lang == "de" else f":{self.verse}"
            if self.verse_end and self.verse_end != self.verse:
                s += f"-{self.verse_end}"
        return s


def find_refs(text: str) -> list[Ref]:
    out = []
    for m in REF_RE.finditer(text):
        book = find_book(m.group(1))
        if not book:
            continue
        c = int(m.group(2))
        v = int(m.group(3)) if m.group(3) else None
        ve = int(m.group(4)) if m.group(4) else None
        out.append(Ref(book.nr, c, v, ve))
    return out


class Scope:
    """Einschränkung, wo ein Name einer Person zugeordnet wird.

    Einträge: "AT", "NT", "Joh", "Mt 1-2", "Mk 1,1-14", "Apg 13,21".
    Leere Liste = überall.
    """

    def __init__(self, items: list[str] | None):
        self.rules: list[tuple] = []
        for it in items or []:
            it = it.strip()
            if it.upper() in ("AT", "OT"):
                self.rules.append(("T", "AT"))
                continue
            if it.upper() == "NT":
                self.rules.append(("T", "NT"))
                continue
            m = re.fullmatch(r"((?:[1-5]\.?\s?)?[^\d\s,]+\.?)\s*(?:(\d+)(?:\s*-\s*(\d+))?(?:,(\d+)(?:-(\d+))?)?)?", it)
            if not m:
                raise ValueError(f"Invalid scope: {it!r}")
            book = find_book(m.group(1))
            if not book:
                raise ValueError(f"Unknown book in scope: {it!r}")
            c1 = int(m.group(2)) if m.group(2) else None
            c2 = int(m.group(3)) if m.group(3) else c1
            v1 = int(m.group(4)) if m.group(4) else None
            v2 = int(m.group(5)) if m.group(5) else v1
            self.rules.append(("B", book.nr, c1, c2, v1, v2))

    def __bool__(self) -> bool:
        return bool(self.rules)

    def contains(self, book: int, chapter: int, verse: int) -> bool:
        if not self.rules:
            return True
        for r in self.rules:
            if r[0] == "T":
                if BY_NR[book].testament == r[1]:
                    return True
                continue
            _, b, c1, c2, v1, v2 = r
            if b != book:
                continue
            if c1 is None:
                return True
            if not (c1 <= chapter <= c2):
                continue
            if v1 is None:
                return True
            if v1 <= verse <= v2:
                return True
        return False
