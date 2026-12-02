"""Personen und Begriffe: Daten laden, im Text finden, häufige Begriffe entdecken.

Quellen:
- data/persons.<lang>.json   kuratierte Personen (Namen, Familie, Belegstellen)
- data/terms.<lang>.json     kuratierte Begriffe (Wortformen als Regex)
- data/stopwords.<lang>.txt  Wörter, die nie ein "Begriff" sind
- <vault>/.bible-vault/persons.json, terms.json  eigene Ergänzungen/Overrides (optional)
- automatisch: die N häufigsten großgeschriebenen Wörter des Textes (ohne Personen)
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .refs import Scope

W = r"A-Za-zÄÖÜäöüßÀ-ÿ"  # Wortzeichen für Grenzen
SENT_START = re.compile(r"(?:^|[.!?:;»«„“\"()–]\s*)$")


@dataclass
class Verse:
    b: int
    c: int
    v: int
    n: str
    t: str
    x: list = field(default_factory=list)
    spans: list = field(default_factory=list)  # (start, end, entity)

    @property
    def key(self) -> tuple[int, int, int]:
        return (self.b, self.c, self.v)


@dataclass(eq=False)  # Identität statt Wertvergleich -> hashbar
class Entity:
    id: str
    kind: str  # person | term
    name: str
    data: dict
    auto: bool = False
    occ: list = field(default_factory=list)  # Verse (eindeutig, in Reihenfolge)
    hits: int = 0
    forms: Counter = field(default_factory=Counter)
    cooc: Counter = field(default_factory=Counter)

    @property
    def autolink(self) -> bool:
        return self.data.get("autolink", True)


def _load_json(p: Path) -> list:
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8"))


def _merge(base: list[dict], extra: list[dict]) -> list[dict]:
    by_id = {e["id"]: i for i, e in enumerate(base)}
    out = list(base)
    for e in extra:
        if e.get("id") in by_id:
            if e.get("remove"):
                out[by_id[e["id"]]] = None
            else:
                out[by_id[e["id"]]] = {**out[by_id[e["id"]]], **e}
        else:
            out.append(e)
    return [e for e in out if e]


def load_entities(data_dir: Path, meta_dir: Path, lang: str) -> tuple[list[Entity], list[Entity], set[str]]:
    persons_raw = _merge(_load_json(data_dir / f"persons.{lang}.json"), _load_json(meta_dir / "persons.json"))
    terms_raw = _merge(_load_json(data_dir / f"terms.{lang}.json"), _load_json(meta_dir / "terms.json"))
    stop_file = data_dir / f"stopwords.{lang}.txt"
    stop = set()
    if stop_file.exists():
        for line in stop_file.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                stop.add(line)
    persons = [Entity(p["id"], "person", p["name"], p) for p in persons_raw]
    terms = [Entity(t["id"], "term", t["name"], t) for t in terms_raw]
    return persons, terms, stop


# ------------------------------------------------------------------ Personen


class PersonMatcher:
    """Ein großer Regex über alle Namen; Mehrdeutigkeiten (z.B. "Maria", "Johannes")
    werden über Scopes (Bücher/Kapitel/Verse) und die Reihenfolge in den Daten gelöst."""

    def __init__(self, persons: list[Entity]):
        self.cands: dict[str, list[tuple[Entity, Scope, Scope]]] = defaultdict(list)
        for p in persons:
            pscope = Scope(p.data.get("scope"))
            names = [p.data.get("match_name", p.name.split(" (")[0])] if not p.data.get("no_name_match") else []
            for a in names + p.data.get("aliases", []):
                if isinstance(a, dict):
                    self.cands[a["name"]].append((p, pscope, Scope(a.get("scope"))))
                else:
                    self.cands[a].append((p, pscope, Scope(None)))
        alts = sorted(self.cands, key=len, reverse=True)
        self.re = re.compile(rf"(?<![{W}])(?P<a>{'|'.join(map(re.escape, alts))})(?:s)?(?![{W}])") if alts else None
        self.names = set(self.cands)

    def match(self, v: Verse) -> list[tuple[int, int, Entity, str]]:
        out = []
        if not self.re:
            return out
        for m in self.re.finditer(v.t):
            a = m.group("a")
            for p, ps, as_ in self.cands[a]:
                if ps.contains(v.b, v.c, v.v) and as_.contains(v.b, v.c, v.v):
                    out.append((m.start(), m.end(), p, m.group(0)))
                    break
        return out


# ------------------------------------------------------------------ Begriffe


class TermMatcher:
    def __init__(self, terms: list[Entity]):
        self.terms = terms
        parts = []
        for i, t in enumerate(terms):
            pats = t.data.get("patterns") or [re.escape(t.name)]
            parts.append(f"(?P<t{i}>{'|'.join(pats)})")
        self.re = re.compile(rf"(?<![{W}])(?:{'|'.join(parts)})(?![{W}])") if parts else None

    def match(self, v: Verse) -> list[tuple[int, int, Entity, str]]:
        out = []
        if not self.re:
            return out
        for m in self.re.finditer(v.t):
            i = int(m.lastgroup[1:])
            out.append((m.start(), m.end(), self.terms[i], m.group(0)))
        return out


def _order_terms(terms: list[Entity]) -> list[Entity]:
    # Mehrwort-Begriffe zuerst ("Reich Gottes" vor "Gott")
    return sorted(terms, key=lambda t: (-max((p.count(" ") for p in t.data.get("patterns", [t.name])), default=0)))


TOKEN_RE = re.compile(rf"(?<![{W}])[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ]?[a-zäöüß]+)*(?![{W}])")
SUFFIXES = ("ern", "en", "er", "es", "e", "n", "s")


def discover_terms(verses: list[Verse], person_names: set[str], stop: set[str], covered, n: int, lang: str):
    """Findet die n häufigsten großgeschriebenen Wörter (nicht am Satzanfang, keine Personen,
    nicht schon durch kuratierte Begriffe abgedeckt) und fasst einfache Wortformen zusammen."""
    counts: Counter = Counter()
    for v in verses:
        cov = covered.get(v.key, [])
        for m in TOKEN_RE.finditer(v.t):
            tok = m.group(0)
            if tok in person_names or tok.rstrip("s") in person_names:
                continue
            if SENT_START.search(v.t[: m.start()]):
                continue
            if any(s <= m.start() < e for s, e in cov):
                continue
            counts[tok] += 1
    group_of: dict[str, str] = {}

    def bases(tok: str):
        """Mögliche Grundformen: Endung ab, ggf. Umlaut zurück (Völker->Volk, Söhne->Sohn)."""
        for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u")):  # Brüder -> Bruder
            i = tok.rfind(a)
            if i >= 0:
                yield tok[:i] + b + tok[i + 1:]
        for suf in SUFFIXES:
            if tok.endswith(suf) and len(tok) - len(suf) >= 2:
                stem = tok[: -len(suf)]
                yield stem
                for a, b in (("äu", "au"), ("ä", "a"), ("ö", "o"), ("ü", "u")):
                    i = stem.rfind(a)
                    if i >= 0:
                        yield stem[:i] + b + stem[i + len(a):]

    for tok in sorted(counts, key=len):
        for base in bases(tok):
            if base in group_of:
                group_of[tok] = group_of[base]
                break
        else:
            group_of[tok] = tok
    groups: dict[str, Counter] = defaultdict(Counter)
    for tok, c in counts.items():
        groups[group_of[tok]][tok] = c
    ranked = sorted(groups.items(), key=lambda kv: -sum(kv[1].values()))
    out = []
    for base, forms in ranked:
        if base in stop or len(base) < 3:
            continue
        name = forms.most_common(1)[0][0] if base not in forms else base
        out.append(Entity(
            id="auto-" + base.lower(), kind="term", name=name, auto=True,
            data={"name": name, "patterns": [re.escape(f) for f in sorted(forms, key=len, reverse=True)], "auto": True},
        ))
        if len(out) >= n:
            break
    return out, counts, group_of


# ------------------------------------------------------------------ Analyse


def analyze(verses: list[Verse], persons: list[Entity], terms: list[Entity], stop: set[str], auto_n: int, lang: str):
    pm = PersonMatcher(persons)
    # Pass 1: kuratierte Begriffe -> abgedeckte Bereiche für die Entdeckung
    terms = _order_terms(terms)
    tm = TermMatcher(terms)
    covered: dict = {}
    for v in verses:
        spans = [(s, e) for s, e, _, _ in tm.match(v)] + [(s, e) for s, e, _, _ in pm.match(v)]
        if spans:
            covered[v.key] = spans
    known = {t.name for t in terms}
    auto, counts, group_of = discover_terms(verses, pm.names, stop | known, covered, auto_n, lang) if auto_n else ([], Counter(), {})
    all_terms = terms + auto
    tm = TermMatcher(all_terms)

    # Pass 2: alles zählen
    for v in verses:
        found = []
        for s, e, ent, txt in pm.match(v) + tm.match(v):
            found.append((s, e, ent, txt))
            ent.hits += 1
            ent.forms[txt] += 1
        seen = []
        for s, e, ent, _ in found:
            if ent not in seen:
                seen.append(ent)
                ent.occ.append(v)
        for a in seen:
            for b in seen:
                if a is not b:
                    a.cooc[b.id] += 1
        # nicht überlappende Spans für Auto-Links: Personen vor Begriffen, längere zuerst
        found.sort(key=lambda f: (0 if f[2].kind == "person" else 1, -(f[1] - f[0]), f[0]))
        taken = []
        for s, e, ent, _ in found:
            if all(e <= ts or s >= te for ts, te, _ in taken):
                taken.append((s, e, ent))
        v.spans = sorted(taken, key=lambda t: t[0])
    candidates = sorted(((tok, c) for tok, c in counts.items() if group_of.get(tok, tok) not in stop),
                        key=lambda kv: -kv[1])
    return all_terms, candidates, group_of
