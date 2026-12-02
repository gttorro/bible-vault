"""Ordner- und Dateistruktur eines Vaults (eine Übersetzung = ein Wurzelordner)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .books import BOOKS, Book
from .i18n import labels

REPO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_DIR / "data"
TEMPLATE_DIR = REPO_DIR / "templates"


def safe_name(s: str) -> str:
    """Dateinamen-tauglich (Windows/macOS/Linux) und ohne Zeichen, die Wiki-Links stören."""
    s = re.sub(r'[\\/:*?"<>|#^\[\]]', "", s)
    return re.sub(r"\s+", " ", s).strip().rstrip(".")


@dataclass
class Config:
    vault: Path
    translation: str = "HFA"
    text_lang: str = "de"  # Sprache der Übersetzung
    struct_lang: str = "de"  # Sprache der Struktur (Labels)
    books: str = "all"
    link_style: str = "wiki"  # wiki | markdown
    autolink: str = "first"  # first | all | none
    crossrefs: bool = True
    auto_terms: int = 100
    delay: float = 1.0
    obsidian: bool = True
    translation_name: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def meta_dir(self) -> Path:
        return self.vault / ".bible-vault"

    @property
    def config_file(self) -> Path:
        return self.meta_dir / f"config-{self.translation}.json"

    def save(self) -> None:
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        d = {k: v for k, v in self.__dict__.items() if k not in ("vault", "extra")}
        self.config_file.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, file: Path) -> "Config":
        d = json.loads(file.read_text(encoding="utf-8"))
        vault = file.parent.parent
        return cls(vault=vault, **{k: v for k, v in d.items() if k in cls.__dataclass_fields__ and k != "vault"})


class Layout:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.L = labels(cfg.struct_lang)
        self.tl = cfg.text_lang
        self.vault = cfg.vault
        self.root = self.vault / safe_name(self.L["root"].format(code=cfg.translation, lang=cfg.text_lang.upper()))

    # Ordner
    def testament_dir(self, t: str) -> Path:
        return self.root / (self.L["ot"] if t == "AT" else self.L["nt"])

    @property
    def persons_dir(self) -> Path:
        return self.root / self.L["persons"]

    @property
    def terms_dir(self) -> Path:
        return self.root / self.L["terms"]

    @property
    def notes_dir(self) -> Path:
        return self.root / self.L["notes"]

    @property
    def templates_dir(self) -> Path:
        return self.notes_dir / self.L["templates"]

    def book_dir(self, b: Book) -> Path:
        return self.testament_dir(b.testament) / safe_name(f"{b.nr:02d} {b.name(self.tl)}")

    # Dateien
    def chapter_title(self, b: Book, c: int) -> str:
        if b.nr == 19:  # "Psalm 23" statt "Psalmen 23" (de und en gleich)
            return f"Psalm {c}"
        return f"{b.name(self.tl)} {c}"

    def chapter_file(self, b: Book, c: int) -> Path:
        return self.book_dir(b) / f"{safe_name(self.chapter_title(b, c))}.md"

    def book_title(self, b: Book) -> str:
        suffix = "Buch" if self.cfg.struct_lang == "de" else "Book"
        return f"{b.name(self.tl)} ({suffix})"

    def book_file(self, b: Book) -> Path:
        return self.book_dir(b) / f"{safe_name(self.book_title(b))}.md"

    def person_file(self, name: str) -> Path:
        return self.persons_dir / f"{safe_name(name)}.md"

    def term_file(self, name: str) -> Path:
        return self.terms_dir / f"{safe_name(name)}.md"

    @property
    def overview_file(self) -> Path:
        return self.root / f"{self.L['overview']}.md"

    def rel(self, p: Path) -> str:
        return p.relative_to(self.vault).as_posix()


def books_in_cache(cfg: Config) -> list[Book]:
    d = cfg.meta_dir / "cache" / cfg.translation
    if not d.exists():
        return []
    nrs = {int(p.name) for p in d.iterdir() if p.is_dir() and p.name.isdigit()}
    return [b for b in BOOKS if b.nr in nrs]
