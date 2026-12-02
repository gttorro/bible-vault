"""Markdown-Hilfen: Links, Frontmatter, Auto-Bereiche.

Auto-Bereiche sind mit HTML-Kommentaren markiert (in Obsidian und den meisten
Markdown-Programmen unsichtbar):

    <!-- bv:begin text -->
    ... wird bei jedem Build neu geschrieben ...
    <!-- bv:end text -->

Alles außerhalb dieser Bereiche gehört dir und bleibt beim Neu-Bau erhalten.
Eigene Frontmatter-Felder bleiben ebenfalls erhalten.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
from pathlib import Path

BLOCK_RE = re.compile(r"<!-- bv:begin (\S+) -->\n?(.*?)<!-- bv:end \1 -->", re.S)


_WIKILINK = re.compile(r"\[\[[^\]]*\]\]")


def table(lines: list[str]) -> str:
    r"""Fügt Tabellenzeilen zusammen und maskiert '|' in Wiki-Links als '\|',
    damit [[Pfad|Text]] nicht als Spaltentrenner gelesen wird."""
    return "\n".join(_WIKILINK.sub(lambda m: m.group(0).replace("|", r"\|"), ln) for ln in lines)


def block(name: str, content: str) -> str:
    content = content.strip("\n").rstrip()
    # Tabellen brauchen in Obsidian (und GFM) eine Leerzeile davor/danach,
    # sonst wird die Kommentarzeile als Absatz gelesen und die Tabelle als Fließtext.
    pad = "\n" if content.startswith("|") else ""
    return f"<!-- bv:begin {name} -->\n{pad}{content}\n{pad}<!-- bv:end {name} -->"


class Linker:
    """Erzeugt Links im gewählten Stil.

    wiki:     [[Pfad/zur Datei#^v3|Text]]   (Obsidian, Foam, Logseq, ...)
    markdown: [Text](../relativer/pfad.md)  (jedes Markdown-Programm, GitHub, ...)
    """

    def __init__(self, vault: Path, style: str = "wiki"):
        self.vault = vault
        self.style = style

    def link(self, src: Path, target: Path, text: str, anchor: str | None = None) -> str:
        text = text.replace("|", "/").replace("]", ")").replace("[", "(")
        if self.style == "markdown":
            rel = os.path.relpath(target, src.parent).replace(os.sep, "/")
            href = urllib.parse.quote(rel)
            if anchor:
                href += "#" + urllib.parse.quote(anchor)
            return f"[{text}]({href})"
        rel = target.relative_to(self.vault).with_suffix("").as_posix()
        a = f"#{anchor}" if anchor else ""
        return f"[[{rel}{a}|{text}]]"


# ---------------------------------------------------------------- Frontmatter


def yaml_scalar(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return json.dumps(str(v), ensure_ascii=False)


def frontmatter(data: dict) -> str:
    lines = ["---"]
    for k, v in data.items():
        if v is None:
            continue
        if isinstance(v, list):
            if not v:
                lines.append(f"{k}: []")
            else:
                lines.append(f"{k}:")
                lines += [f"  - {yaml_scalar(x)}" for x in v]
        else:
            lines.append(f"{k}: {yaml_scalar(v)}")
    lines.append("---")
    return "\n".join(lines)


def split_frontmatter(text: str) -> tuple[list[tuple[str, list[str]]], str]:
    """Teilt in [(key, zeilen)] und Rest. Bewusst simpel (nur Top-Level-Keys)."""
    if not text.startswith("---"):
        return [], text
    end = text.find("\n---", 3)
    if end < 0:
        return [], text
    fm = text[3:end].strip("\n")
    rest = text[end + 4 :].lstrip("\n")
    entries: list[tuple[str, list[str]]] = []
    for line in fm.split("\n"):
        m = re.match(r"^([A-Za-z0-9_äöüÄÖÜß-]+):", line)
        if m:
            entries.append((m.group(1), [line]))
        elif entries:
            entries[-1][1].append(line)
    return entries, rest


def parse_frontmatter(text: str) -> dict:
    """Minimal-YAML: key: wert | key: [a, b] | key:\n  - a"""
    entries, _ = split_frontmatter(text)
    out: dict = {}
    for key, lines in entries:
        first = lines[0].split(":", 1)[1].strip()
        if first.startswith("[") and first.endswith("]"):
            out[key] = [_unq(x) for x in _split_list(first[1:-1])]
        elif first:
            out[key] = _unq(first)
        else:
            out[key] = [_unq(ln.strip()[1:].strip()) for ln in lines[1:] if ln.strip().startswith("-")]
    return out


def _split_list(s: str) -> list[str]:
    parts, cur, q = [], "", None
    depth = 0
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == "[":
            depth += 1
            cur += ch
        elif ch == "]":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _unq(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        try:
            return json.loads(s) if s[0] == '"' else s[1:-1]
        except json.JSONDecodeError:
            return s[1:-1]
    return s


# ---------------------------------------------------------------- Schreiben


def write_managed(path: Path, new_text: str) -> bool:
    """Schreibt eine generierte Datei, ohne Nutzerinhalte zu zerstören.

    - Datei neu: wird komplett geschrieben.
    - Datei vorhanden: nur Auto-Bereiche und eigene Frontmatter-Keys werden ersetzt,
      Nutzer-Keys und alles außerhalb der Bereiche bleibt erhalten.
    Gibt True zurück, wenn sich etwas geändert hat.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new_text, encoding="utf-8")
        return True
    old = path.read_text(encoding="utf-8")
    new_fm, new_body = split_frontmatter(new_text)
    old_fm, old_body = split_frontmatter(old)

    # Frontmatter mergen: unsere Keys aktualisieren, fremde behalten
    ours = {k: lines for k, lines in new_fm}
    merged = []
    seen = set()
    for k, lines in old_fm:
        if k in ours:
            merged.append(ours[k])
            seen.add(k)
        else:
            merged.append(lines)
    for k, lines in new_fm:
        if k not in seen:
            merged.append(lines)

    # Auto-Bereiche ersetzen
    new_blocks = {m.group(1): m.group(0) for m in BLOCK_RE.finditer(new_body)}
    body = old_body
    for name, content in new_blocks.items():
        pat = re.compile(r"<!-- bv:begin " + re.escape(name) + r" -->.*?<!-- bv:end " + re.escape(name) + r" -->", re.S)
        if pat.search(body):
            body = pat.sub(lambda _m, c=content: c, body, count=1)
        else:
            body = body.rstrip() + "\n\n" + content + "\n"

    out = body
    if merged:
        out = "---\n" + "\n".join(ln for lines in merged for ln in lines) + "\n---\n\n" + body.lstrip("\n")
    if out != old:
        path.write_text(out, encoding="utf-8")
        return True
    return False


def has_user_content(path: Path, default_lines: set[str]) -> bool:
    """True, wenn außerhalb der Auto-Bereiche etwas steht, das nicht zur Standard-Vorlage gehört
    (Titelzeile, Standard-Überschriften, Hinweis) – also etwas Eigenes."""
    _, body = split_frontmatter(path.read_text(encoding="utf-8"))
    body = BLOCK_RE.sub("", body)
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("# ") or s in default_lines:
            continue
        return True
    return False


def replace_block(path: Path, name: str, content: str) -> bool:
    """Nur einen Auto-Bereich in einer bestehenden Datei ersetzen (z.B. Notiz-Links)."""
    if not path.exists():
        return False
    old = path.read_text(encoding="utf-8")
    new_block = block(name, content)
    pat = re.compile(r"<!-- bv:begin " + re.escape(name) + r" -->.*?<!-- bv:end " + re.escape(name) + r" -->", re.S)
    if pat.search(old):
        new = pat.sub(lambda _m: new_block, old, count=1)
    elif content.strip():
        new = old.rstrip() + "\n\n" + new_block + "\n"
    else:
        return False
    if new != old:
        path.write_text(new, encoding="utf-8")
        return True
    return False
