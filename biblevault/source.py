"""Download und Parsing der Kapitel von bibleserver.com.

- Nur Python-Standardbibliothek.
- Höflich: 1 Anfrage pro Sekunde (einstellbar), Retries mit Backoff.
- Cache: jedes Kapitel wird einmal geladen und als JSON gespeichert
  (<vault>/.bible-vault/cache/<CODE>/<buch>/<kapitel>.json). Ein erneuter Build
  braucht keine Netzwerkzugriffe.
- Es werden nur Daten aus dem Bibeltext selbst übernommen: Überschriften, Verse,
  Querverweise. Fußnoten-Texte liefert die Seite nur verschlüsselt aus – sie werden
  bewusst NICHT übernommen.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from .books import Book, find_book

BASE_URL = "https://www.bibleserver.com"
USER_AGENT = "bible-vault/0.1 (personal offline copy; +https://github.com/gttorro/bible-vault)"


def chapter_url(code: str, book: Book, chapter: int) -> str:
    return f"{BASE_URL}/{urllib.parse.quote(code)}/{urllib.parse.quote(book.slug)}{chapter}"


class _ChapterParser(HTMLParser):
    """Liest <article class="chapter"> aus und baut eine Liste von Elementen:
    {"h": "Überschrift"} oder {"v": 3, "n": "3", "t": "Verstext", "x": ["/HFA/1.Mose6,1", ...]}
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self.codes: list[tuple[int, int, int]] = []
        self.in_article = False
        self.depth = 0  # Element-Tiefe innerhalb des Artikels
        self.stack: list[str] = []  # Rollen pro offenem Element
        self.cur: dict | None = None
        self.heading: list[str] | None = None
        self.ref_href: str | None = None

    VOID = {"br", "img", "hr", "input", "meta", "link", "wbr", "source"}

    def _role_active(self, role: str) -> bool:
        return role in self.stack

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if not self.in_article:
            if tag == "article" and "chapter" in cls.split():
                self.in_article = True
                self.stack = ["article"]
            return
        if tag in self.VOID:
            if tag == "br":
                if self.cur is not None and self._role_active("content") and not self._skipping():
                    self.cur["t"] += "\n"
                elif self.heading is not None:
                    self.heading.append(" ")
            return

        role = "-"
        classes = cls.split()
        if self._skipping():
            role = "skip"
        elif tag in ("header", "footer", "noscript", "button", "svg", "sup") or "d-sr-only" in classes:
            role = "skip"
        elif re.fullmatch(r"h[2-6]", tag) and self.cur is None and "header" not in self.stack:
            role = "heading"
            self.heading = []
        elif tag == "span" and "verse" in classes:
            m = next((re.fullmatch(r"v(\d+?)(\d{3})(\d{3})", c) for c in classes if re.fullmatch(r"v\d{7,8}", c)), None)
            role = "verse"
            code = (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (0, 0, 0)
            self.codes.append(code)
            self.cur = {"v": code[2], "n": "", "t": "", "x": []}
        elif tag == "span" and "verse-number" in classes:
            role = "number"
        elif tag == "span" and "verse-references" in classes:
            role = "refs"
        elif tag == "span" and "verse-content" in classes:
            role = "content"
        elif tag == "a" and "ref-link" in classes:
            role = "reflink"
            self.ref_href = a.get("href", "")
            if self.cur is not None:
                self.cur.setdefault("_reftext", "")
                self.cur["_reftext"] = ""
        self.stack.append(role)

    def _skipping(self) -> bool:
        return "skip" in self.stack

    def handle_endtag(self, tag):
        if not self.in_article:
            return
        if tag in self.VOID:
            return
        if tag == "article" and self.stack and self.stack[0] == "article" and len(self.stack) == 1:
            self.in_article = False
            self.stack = []
            return
        if not self.stack:
            return
        role = self.stack.pop()
        if role == "heading" and self.heading is not None:
            text = _clean("".join(self.heading))
            if text:
                self.items.append({"h": text})
            self.heading = None
        elif role == "verse" and self.cur is not None:
            self.cur["t"] = _clean(self.cur["t"], keep_newlines=True)
            self.cur["n"] = self.cur["n"].strip() or str(self.cur["v"])
            self.cur.pop("_reftext", None)
            self.items.append(self.cur)
            self.cur = None
        elif role == "reflink" and self.cur is not None:
            self.cur["x"].append({"href": self.ref_href or "", "label": _clean(self.cur.get("_reftext", ""))})
            self.ref_href = None

    def handle_data(self, data):
        if not self.in_article or self._skipping():
            return
        if self.heading is not None:
            self.heading.append(data)
            return
        if self.cur is None:
            return
        if "reflink" in self.stack:
            self.cur["_reftext"] = self.cur.get("_reftext", "") + data
        elif "refs" in self.stack:
            return
        elif "number" in self.stack:
            self.cur["n"] += data
        elif "content" in self.stack:
            self.cur["t"] += data


def _clean(s: str, keep_newlines: bool = False) -> str:
    s = s.replace(" ", " ").replace(" ", " ").replace(" ", " ")
    if keep_newlines:
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
        return "\n".join(ln for ln in lines if ln)
    return re.sub(r"\s+", " ", s).strip()


def parse_crossref(href: str, label: str) -> dict | None:
    """'/cross-reference/HFA/Judas1%2C6#verse-1-mose6-2c1' + '1Mo 6,1' -> {"b":1,"c":6,"v":1,"label":..}"""
    m = re.match(r"\s*((?:[1-5]\.?\s?)?[^\d\s,]+\.?)\s*(\d+)(?:,(\d+))?", label)
    if not m:
        return None
    book = find_book(m.group(1))
    if not book:
        return None
    return {"b": book.nr, "c": int(m.group(2)), "v": int(m.group(3)) if m.group(3) else None, "label": label}


def parse_chapter(html: str) -> dict:
    p = _ChapterParser()
    p.feed(html)
    codes = [c for c in p.codes if c != (0, 0, 0)]
    book_nr, chap = (codes[0][0], codes[0][1]) if codes else (0, 0)
    items = []
    for it in p.items:
        if "v" in it:
            xs = []
            for x in it.get("x", []):
                r = parse_crossref(x["href"], x["label"])
                if r:
                    xs.append(r)
            it["x"] = xs
            if not it["x"]:
                it.pop("x")
        items.append(it)
    return {"book": book_nr, "chapter": chap, "items": items}


class Source:
    def __init__(self, code: str, cache_dir: Path, delay: float = 1.0, offline: bool = False, log=print):
        self.code = code
        self.cache_dir = cache_dir / code
        self.delay = delay
        self.offline = offline
        self.log = log
        self._last = 0.0

    def _cache_file(self, book: Book, chapter: int) -> Path:
        return self.cache_dir / f"{book.nr:02d}" / f"{chapter:03d}.json"

    def _get(self, url: str) -> str | None:
        for attempt in range(5):
            wait = self.delay - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "de,en"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    return None
                if e.code in (301, 302, 303, 307, 308):
                    return None
                self.log(f"  HTTP {e.code} – retrying in {2 ** attempt}s")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                self.log(f"  network error ({e}) – retrying in {2 ** attempt}s")
            time.sleep(2 ** attempt)
        raise RuntimeError(f"Could not load {url}")

    def chapter(self, book: Book, chapter: int) -> dict | None:
        """Liefert das Kapitel (aus Cache oder Netz) oder None, wenn es nicht existiert."""
        f = self._cache_file(book, chapter)
        if f.exists():
            data = json.loads(f.read_text(encoding="utf-8"))
            return data if data.get("items") else None
        if self.offline:
            return None
        html = self._get(chapter_url(self.code, book, chapter))
        data = parse_chapter(html) if html else {"book": 0, "chapter": 0, "items": []}
        # bibleserver liefert bei nicht existierenden Kapiteln ein anderes Kapitel aus
        if data["book"] != book.nr or data["chapter"] != chapter:
            data = {"book": book.nr, "chapter": chapter, "items": []}
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data if data["items"] else None

    def book(self, book: Book, progress=None) -> list[dict]:
        chapters = []
        c = 1
        while c <= 200:
            data = self.chapter(book, c)
            if not data:
                break
            chapters.append(data)
            if progress:
                progress(book, c)
            c += 1
        return chapters
