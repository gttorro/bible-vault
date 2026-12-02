"""Eigene Notizen: erkennen, worauf sie sich beziehen, und überall zurückverlinken.

Eine Notiz (jede .md-Datei im Notizen-Ordner, außer _Vorlagen und Dateien mit "_"
am Anfang) bezieht sich auf:

1. Bibelstellen im Frontmatter:      bezug: ["Joh 3,16", "Röm 8"]
2. Bibelstellen im Text:             ... wie in Joh 3,16 steht ...
3. Links auf Kapitel/Verse:          [[Johannes 3#^v16]]  oder  [[Joh 3]]
4. Personen/Begriffe im Frontmatter: personen: [Abraham]   begriffe: [Gnade]
5. Links auf Personen/Begriffe:      [[Abraham]]
6. Erwähnung von Personen- oder kuratierten Begriffsnamen im Text (ganzes Wort)

Daraus entstehen Auto-Bereiche:
- im Kapitel:          "Notizen" (welche Notiz, welche Verse)
- auf Personen/Begriffs-Seiten: "Notizen"
- in der Notiz selbst: "Verknüpfte Bibelstellen" mit Links und Verstext
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .books import BY_NR, find_book
from .layout import Layout
from .mdio import parse_frontmatter, split_frontmatter
from .refs import Ref, find_refs

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#([^\]|]+))?(?:\|([^\]]+))?\]\]")
MDLINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


@dataclass
class Note:
    path: Path
    title: str
    refs: list[Ref] = field(default_factory=list)
    entities: set[str] = field(default_factory=set)  # Dateinamen (ohne .md) von Personen/Begriffen


def _chapter_index(lay: Layout, books) -> dict[str, tuple[int, int]]:
    """Kapitel-Titel und Aliase ("Johannes 3", "Joh 3") -> (buch, kapitel)."""
    idx = {}
    for b in books:
        for c in range(1, 151):
            f = lay.chapter_file(b, c)
            if not f.exists():
                if c > 1:
                    break
                continue
            idx[f.stem.lower()] = (b.nr, c)
            idx[f"{b.abbr(lay.tl)} {c}".lower()] = (b.nr, c)
    return idx


def note_files(lay: Layout) -> list[Path]:
    if not lay.notes_dir.exists():
        return []
    out = []
    for p in sorted(lay.notes_dir.rglob("*.md")):
        rel = p.relative_to(lay.notes_dir)
        if rel.parts[0] == lay.L["templates"] or p.name.startswith("_"):
            continue
        out.append(p)
    return out


def collect_notes(lay: Layout, books, entity_names: dict[str, str], name_patterns: dict[str, re.Pattern]) -> list[Note]:
    """entity_names: kleingeschriebener Name/Dateiname -> Dateiname.
    name_patterns: Dateiname -> Regex für Erwähnungen im Fließtext."""
    chap_idx = _chapter_index(lay, books)
    L = lay.L
    notes = []
    for p in note_files(lay):
        text = p.read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        _, body = split_frontmatter(text)
        # eigene Auto-Bereiche nicht erneut auswerten
        body = re.sub(r"<!-- bv:begin (\S+) -->.*?<!-- bv:end \1 -->", "", body, flags=re.S)
        # Code (```…``` und `…`) ist Beispieltext, kein Bezug
        body = re.sub(r"```.*?```", "", body, flags=re.S)
        body = re.sub(r"`[^`\n]*`", "", body)
        n = Note(p, p.stem)
        # 1) Frontmatter-Bezug
        refs_fm = fm.get(L["k_refs"]) or fm.get("bezug") or fm.get("refs") or []
        if isinstance(refs_fm, str):
            refs_fm = [refs_fm]
        for r in refs_fm:
            n.refs += find_refs(r)
        # 3/5) Links
        for m in WIKILINK_RE.finditer(body):
            target = m.group(1).strip().split("/")[-1]
            anchor = m.group(2) or ""
            key = target.lower()
            if key in chap_idx:
                b, c = chap_idx[key]
                vm = re.match(r"\^v(\d+)", anchor)
                n.refs.append(Ref(b, c, int(vm.group(1)) if vm else None))
            elif key in entity_names:
                n.entities.add(entity_names[key])
        for m in MDLINK_RE.finditer(body):
            target = Path(re.sub(r"%20", " ", m.group(2).split("#")[0])).stem.lower()
            if target in chap_idx:
                b, c = chap_idx[target]
                n.refs.append(Ref(b, c))
            elif target in entity_names:
                n.entities.add(entity_names[target])
        # 2) Stellenangaben im Text (Links vorher entfernen)
        plain = WIKILINK_RE.sub(lambda m: m.group(3) or "", body)
        plain = MDLINK_RE.sub(lambda m: m.group(1), plain)
        n.refs += find_refs(plain)
        # 4) Frontmatter Personen/Begriffe
        for key in (L["k_persons"], L["k_terms"], "personen", "begriffe", "persons", "terms"):
            vals = fm.get(key) or []
            if isinstance(vals, str):
                vals = [vals]
            for v in vals:
                v = re.sub(r"^\[\[|\]\]$", "", v.strip()).split("|")[0].split("/")[-1].lower()
                if v in entity_names:
                    n.entities.add(entity_names[v])
        # 6) Erwähnungen im Text
        for fname, pat in name_patterns.items():
            if pat.search(plain) or pat.search(n.title):
                n.entities.add(fname)
        # nur Stellen behalten, deren Kapitel existiert
        n.refs = [r for r in dict.fromkeys(n.refs) if lay.chapter_file(BY_NR[r.book], r.chapter).exists()]
        notes.append(n)
    return notes


def chapter_note_index(notes: list[Note]) -> dict[tuple[int, int], list[tuple[Note, list[Ref]]]]:
    idx: dict = defaultdict(list)
    for n in notes:
        per: dict = defaultdict(list)
        for r in n.refs:
            per[(r.book, r.chapter)].append(r)
        for k, rs in per.items():
            idx[k].append((n, rs))
    return idx


def entity_note_index(notes: list[Note]) -> dict[str, list[Note]]:
    idx: dict = defaultdict(list)
    for n in notes:
        for e in n.entities:
            idx[e].append(n)
    return idx
