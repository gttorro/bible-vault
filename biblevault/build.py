"""Baut den Vault: Kapitel, Bücher, Personen, Begriffe, Übersichten, Notiz-Verknüpfungen."""

from __future__ import annotations

import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import obsidian
from .books import BY_NR, Book, select_books
from .entities import Entity, Verse, analyze, load_entities
from .layout import DATA_DIR, Config, Layout, books_in_cache
from .mdio import Linker, block, frontmatter, table, write_managed
from .notes import chapter_note_index, collect_notes, entity_note_index
from .refs import Ref
from .source import Source, chapter_url


def md_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]").replace("*", "\\*")


def truncate(s: str, n: int = 220) -> str:
    s = s.replace("\n", " ")
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + " …"


class Builder:
    def __init__(self, cfg: Config, log=print, offline: bool = False):
        self.cfg = cfg
        self.log = log
        self.lay = Layout(cfg)
        self.L = self.lay.L
        self.tl = cfg.text_lang
        self.sl = cfg.struct_lang
        self.lk = Linker(cfg.vault, cfg.link_style)
        self.src = Source(cfg.translation, cfg.meta_dir / "cache", delay=cfg.delay, offline=offline, log=log)
        self.chapters: dict[int, list[dict]] = {}
        self.verses: list[Verse] = []
        self.verse_by_key: dict[tuple, Verse] = {}
        self.written = 0
        self.generated: set[Path] = set()

    # ----------------------------------------------------------- Helfer
    def ref_label(self, b: int, c: int, v: int | None = None) -> str:
        return Ref(b, c, v).label(self.tl)

    def vlink(self, src: Path, b: int, c: int, v: int | None = None, text: str | None = None) -> str:
        """Link auf Kapitel/Vers – oder reiner Text, wenn das Kapitel nicht gebaut wurde."""
        book = BY_NR[b]
        text = text or self.ref_label(b, c, v)
        if not any(ch["chapter"] == c for ch in self.chapters.get(b, [])):
            return md_escape(text)
        anchor = None
        if v:
            verse = self.verse_by_key.get((b, c, v))
            anchor = f"^v{verse.v if verse else v}"
        return self.lk.link(src, self.lay.chapter_file(book, c), text, anchor)

    def elink(self, src: Path, ent: Entity, text: str | None = None) -> str:
        f = self.lay.person_file(ent.name) if ent.kind == "person" else self.lay.term_file(ent.name)
        return self.lk.link(src, f, text or ent.name)

    def efile(self, ent: Entity) -> Path:
        return self.lay.person_file(ent.name) if ent.kind == "person" else self.lay.term_file(ent.name)

    def prop_link(self, ent: Entity) -> str:
        """Link für Frontmatter-Listen (Obsidian-Properties verstehen Wiki-Links)."""
        if self.cfg.link_style == "wiki":
            return f"[[{self.lay.rel(self.efile(ent))[:-3]}|{ent.name}]]"
        return ent.name

    def write(self, path: Path, text: str) -> None:
        self.generated.add(path.resolve())
        if write_managed(path, text):
            self.written += 1

    def cleanup(self) -> None:
        """Personen-/Begriffsseiten, die dieser Build nicht mehr erzeugt (z.B. geänderte Auto-Begriffe):
        ohne eigene Inhalte -> löschen, mit eigenen Inhalten -> behalten und melden."""
        from .mdio import has_user_content
        L = self.L
        defaults = {f"## {L['h_my_notes']}", f"## {L['h_definition']}", "> [!info]", f"> {L['term_hint']}"}
        kept = []
        for d in (self.lay.persons_dir, self.lay.terms_dir):
            if not d.exists():
                continue
            for f in d.glob("*.md"):
                if f.resolve() in self.generated:
                    continue
                if has_user_content(f, defaults):
                    kept.append(f.name)
                else:
                    f.unlink()
        if kept:
            self.log("  No longer generated, but kept because they contain your own content: " + ", ".join(kept))

    def quote(self, v: Verse, ent: Entity | None = None) -> str:
        t = v.t.replace("\n", " ")
        if ent:
            spans = [(s, e) for s, e, en in v.spans if en is ent]
            for s, e in reversed(spans):
                t = t[:s] + "**" + t[s:e] + "**" + t[e:]
        return f"„{truncate(t, 260)}“" if self.tl == "de" else f"“{truncate(t, 260)}”"

    # ----------------------------------------------------------- Laden
    def load(self, books: list[Book], download: bool) -> None:
        total = sum(b.chapters_hint for b in books)
        done = 0
        t0 = time.time()
        for b in books:
            if download:
                self.log(f"  {b.name(self.tl)} …")

            def prog(book, c):
                nonlocal done
                done += 1
                if download and done % 25 == 0:
                    el = time.time() - t0
                    self.log(f"    {done}/{total} chapters ({el:.0f}s)")

            chs = self.src.book(b, prog)
            if not chs:
                self.log(f"  ! {b.name(self.tl)}: no chapters found")
                continue
            self.chapters[b.nr] = chs
            for ch in chs:
                for it in ch["items"]:
                    if "v" in it:
                        v = Verse(b.nr, ch["chapter"], it["v"], it["n"], it["t"], it.get("x", []))
                        self.verses.append(v)
                        self.verse_by_key[v.key] = v
                        # zusammengefasste Verse ("4-5"): jede Nummer zeigt auf denselben Vers
                        m = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", v.n)
                        if m:
                            for k in range(int(m.group(1)), int(m.group(2)) + 1):
                                self.verse_by_key.setdefault((b.nr, ch["chapter"], k), v)

    # ----------------------------------------------------------- Kapitel
    def render_chapter(self, b: Book, ch: dict, prev_c, next_c, notes_idx) -> str:
        L, lay = self.L, self.lay
        c = ch["chapter"]
        path = lay.chapter_file(b, c)
        verses = [self.verse_by_key[(b.nr, c, it["v"])] for it in ch["items"] if "v" in it]

        per = Counter()
        for v in verses:
            for ent in dict.fromkeys(en for _, _, en in v.spans):
                per[ent] += 1
        persons = [e for e, _ in per.most_common() if e.kind == "person"]
        terms = [e for e, _ in per.most_common() if e.kind == "term"]

        tags = [L["tag_root"], f"{L['tag_root']}/{L['tag_ot'] if b.testament == 'AT' else L['tag_nt']}",
                f"{L['tag_root']}/{L['tag_book']}/{re.sub(r'[^a-z0-9äöüß]+', '-', b.name(self.tl).lower()).strip('-')}"]
        fm = frontmatter({
            L["k_type"]: L["t_chapter"],
            L["k_translation"]: self.cfg.translation,
            L["k_testament"]: L["ot"] if b.testament == "AT" else L["nt"],
            L["k_book"]: b.name(self.tl),
            L["k_book_nr"]: b.nr,
            L["k_chapter"]: c,
            L["k_verses"]: len(verses),
            L["k_author"]: b.author(self.sl),
            L["k_persons"]: [self.prop_link(e) for e in persons],
            L["k_terms"]: [self.prop_link(e) for e in terms[:25]],
            L["k_aliases"]: [f"{b.abbr(self.tl)} {c}"],
            L["k_tags"]: tags,
            L["k_source"]: chapter_url(self.cfg.translation, b, c),
            "cssclasses": ["bible-chapter"],
        })

        def nav() -> str:
            parts = []
            if prev_c:
                pb, pc = prev_c
                parts.append(self.lk.link(path, lay.chapter_file(pb, pc), f"‹ {lay.chapter_title(pb, pc)}"))
            parts.append(self.lk.link(path, lay.book_file(b), b.name(self.tl)))
            if next_c:
                nb, nc = next_c
                parts.append(self.lk.link(path, lay.chapter_file(nb, nc), f"{lay.chapter_title(nb, nc)} ›"))
            return " · ".join(parts)

        linked: set = set()
        lines = []
        for it in ch["items"]:
            if "h" in it:
                lines.append(f"### {md_escape(it['h'])}")
                continue
            v = self.verse_by_key[(b.nr, c, it["v"])]
            out, pos = [], 0
            for s, e, ent in v.spans:
                if self.cfg.autolink == "none" or not ent.autolink:
                    continue
                if self.cfg.autolink == "first" and ent.id in linked:
                    continue
                linked.add(ent.id)
                out.append(md_escape(v.t[pos:s]))
                out.append(self.elink(path, ent, v.t[s:e]))
                pos = e
            out.append(md_escape(v.t[pos:]))
            text = "".join(out).replace("\n", "  \n")
            lines.append(f"**{v.n}** {text} ^v{v.v}")
        body_text = "\n\n".join(lines)

        def ent_list(ents):
            return " · ".join(f"{self.elink(path, e)} ({per[e]})" for e in ents)

        meta = []
        if persons:
            meta.append(f"## {L['h_persons']}\n\n{ent_list(persons)}")
        if terms:
            meta.append(f"## {L['h_terms']}\n\n{ent_list(terms[:30])}")
        xr = []
        if self.cfg.crossrefs:
            for v in verses:
                if v.x:
                    links = ", ".join(
                        self.vlink(path, x["b"], x["c"], x.get("v"), Ref(x["b"], x["c"], x.get("v")).label(self.tl))
                        for x in v.x if x["b"] in BY_NR
                    )
                    xr.append(f"> - {L['verse_short']} {v.n} → {links}")
        if xr:
            meta.append(f"> [!quote]- {L['h_crossrefs']}\n" + "\n".join(xr))

        return "\n\n".join([
            fm,
            f"# {lay.chapter_title(b, c)}",
            block("nav", nav()),
            block("text", body_text),
            block("meta", "\n\n".join(meta)),
            block("notes", self.render_chapter_notes(path, notes_idx.get((b.nr, c), []))),
            f"## {L['h_my_notes']}\n\n",
            block("nav-bottom", nav()),
        ]) + "\n"

    def render_chapter_notes(self, path: Path, entries) -> str:
        if not entries:
            return ""
        L = self.L
        lines = [f"## {L['h_notes']}", ""]
        for note, refs in entries:
            vs = sorted({r.verse for r in refs if r.verse})
            vtxt = f" → {L['verse_short']} " + ", ".join(
                self.vlink(path, refs[0].book, refs[0].chapter, v, str(v)) for v in vs) if vs else ""
            lines.append(f"- {self.lk.link(path, note.path, note.title)}{vtxt}")
        return "\n".join(lines)

    # ----------------------------------------------------------- Bücher
    def render_book(self, b: Book, chs: list[dict], persons_top: list[Entity]) -> str:
        L, lay = self.L, self.lay
        path = lay.book_file(b)
        fm = frontmatter({
            L["k_type"]: L["t_book"],
            L["k_translation"]: self.cfg.translation,
            L["k_testament"]: L["ot"] if b.testament == "AT" else L["nt"],
            L["k_book"]: b.name(self.tl),
            L["k_book_nr"]: b.nr,
            L["k_author"]: b.author(self.sl),
            L["k_chapters"]: len(chs),
            L["k_persons"]: [self.prop_link(e) for e in persons_top],
            L["k_aliases"]: [b.name(self.tl), b.abbr(self.tl)],
            L["k_tags"]: [L["tag_root"], f"{L['tag_root']}/{L['t_book']}"],
        })
        rows = []
        for ch in chs:
            c = ch["chapter"]
            heads = [it["h"] for it in ch["items"] if "h" in it]
            ht = f" – {md_escape(' · '.join(heads))}" if heads else ""
            rows.append(f"- {self.lk.link(path, lay.chapter_file(b, c), lay.chapter_title(b, c))}{ht}")
        info = [
            f"| | |", "|---|---|",
            f"| {L['f_testament']} | {L['ot'] if b.testament == 'AT' else L['nt']} |",
            f"| {L['f_author']} | {b.author(self.sl)} |",
            f"| {L['f_chapters']} | {len(chs)} |",
        ]
        if persons_top:
            info.append(f"| {L['persons']} | " + ", ".join(self.elink(path, e) for e in persons_top[:12]) + " |")
        return "\n\n".join([
            fm, f"# {b.name(self.tl)}",
            block("info", table(info)),
            block("chapters", f"## {L['h_chapters']}\n\n" + "\n".join(rows)),
            f"## {L['h_my_notes']}\n\n",
        ]) + "\n"

    # ----------------------------------------------------------- Verteilung
    def occ_by_book(self, path: Path, ent: Entity) -> str:
        L = self.L
        if not ent.occ:
            return L["no_occ"]
        by_book: dict[int, Counter] = defaultdict(Counter)
        for v in ent.occ:
            by_book[v.b][v.c] += 1
        lines = []
        for bnr in sorted(by_book):
            b = BY_NR[bnr]
            cs = by_book[bnr]
            links = ", ".join(
                self.lk.link(path, self.lay.chapter_file(b, c), f"{c}" + (f" ({n})" if n > 1 else ""))
                for c, n in sorted(cs.items())
            )
            lines.append(f"- **{b.name(self.tl)}** ({sum(cs.values())}): {links}")
        return "\n".join(lines)

    def top_books(self, src: Path, ent: Entity, n=5) -> str:
        """Häufigste Bücher – verlinkt auf die Buchseite, sofern das Buch gebaut wurde."""
        cnt = Counter(v.b for v in ent.occ)
        parts = []
        for b, k in cnt.most_common(n):
            book = BY_NR[b]
            name = book.name(self.tl)
            label = self.lk.link(src, self.lay.book_file(book), name) if b in self.chapters else md_escape(name)
            parts.append(f"{label} ({k})")
        return ", ".join(parts)

    def spread(self, items: list, n: int) -> list:
        if len(items) <= n:
            return items
        step = (len(items) - 1) / (n - 1)
        return [items[round(i * step)] for i in range(n)]

    # ----------------------------------------------------------- Personen
    def render_person(self, p: Entity, by_id: dict[str, Entity], rel: dict, notes: list) -> str:
        L, lay = self.L, self.lay
        path = lay.person_file(p.name)
        d = p.data
        father = by_id.get(d.get("father"))
        mother = by_id.get(d.get("mother"))
        spouses = rel["spouses"][p.id]
        children = rel["children"][p.id]
        siblings = rel["siblings"][p.id]

        def links(ents):
            return ", ".join(self.elink(path, e) for e in ents) or "–"

        aliases = [a if isinstance(a, str) else a["name"] for a in d.get("aliases", [])]
        first = p.occ[0] if p.occ else None
        fm = frontmatter({
            L["k_type"]: L["t_person"],
            L["k_translation"]: self.cfg.translation,
            L["k_aliases"]: aliases,
            L["k_count"]: len(p.occ),
            L["k_testament"]: sorted({L["ot"] if BY_NR[v.b].testament == "AT" else L["nt"] for v in p.occ}),
            L["k_tags"]: [L["tag_root"], f"{L['tag_root']}/{L['t_person']}"],
        })
        prof = [f"## {L['h_profile']}", "", "| | |", "|---|---|", f"| {L['f_name']} | **{p.name}** |"]
        if aliases:
            prof.append(f"| {L['f_aliases']} | {', '.join(aliases)} |")
        prof += [
            f"| {L['f_father']} | {links([father] if father else [])} |",
            f"| {L['f_mother']} | {links([mother] if mother else [])} |",
            f"| {L['f_spouses']} | {links(spouses)} |",
            f"| {L['f_siblings']} | {links(siblings)} |",
            f"| {L['f_children']} | {links(children)} |",
            f"| {L['f_count']} | {len(p.occ)} ({L['in_chapters'].format(n=len({(v.b, v.c) for v in p.occ}))}) |",
            f"| {L['f_first']} | {self.vlink(path, first.b, first.c, first.v) if first else '–'} |",
            f"| {L['f_books']} | {self.top_books(path, p) or '–'} |",
        ]
        out = [table(prof)]
        if d.get("summary"):
            out.append(f"## {L['h_summary']}\n\n{d['summary']}")
        tree = self.family_tree(p, by_id, rel)
        if tree:
            src = [r for r in d.get("family_refs", [])]
            srcline = ""
            if src:
                srcline = f"\n\n*{L['family_src']}:* " + ", ".join(self.ref_links(path, s) for s in src)
            out.append(f"## {L['h_family']}\n\n{tree}{srcline}")
        keys = []
        for s in d.get("refs", []):
            keys.append(self.ref_quote(path, s, p))
        if keys:
            out.append(f"## {L['h_key_refs']}\n\n" + "\n".join(keys))

        return "\n\n".join([
            fm, f"# {p.name}",
            block("profile", "\n\n".join(out)),
            f"## {L['h_my_notes']}\n\n",
            block("notes", self.render_entity_notes(path, notes)),
            block("occurrences", f"## {L['h_occurrences']}\n\n" + self.occ_by_book(path, p)),
        ]) + "\n"

    def ref_links(self, path: Path, s: str) -> str:
        from .refs import find_refs
        rs = find_refs(s)
        if not rs:
            return md_escape(s)
        r = rs[0]
        return self.vlink(path, r.book, r.chapter, r.verse, r.label(self.tl))

    def ref_quote(self, path: Path, s: str, ent: Entity | None = None) -> str:
        from .refs import find_refs
        rs = find_refs(s)
        if not rs:
            return f"- {md_escape(s)}"
        r = rs[0]
        v = self.verse_by_key.get((r.book, r.chapter, r.verse or 1))
        link = self.ref_links(path, s)
        if v and r.verse:
            return f"- {link} – {self.quote(v, ent)}"
        return f"- {link}"

    def family_tree(self, p: Entity, by_id: dict, rel: dict) -> str:
        d = p.data
        nodes: dict[str, Entity] = {p.id: p}
        edges: list[str] = []

        def nid(e: Entity) -> str:
            return "n_" + re.sub(r"\W", "_", e.id)

        def add(e):
            nodes[e.id] = e

        parents = [by_id[x] for x in (d.get("father"), d.get("mother")) if x in by_id]
        for par in parents:
            add(par)
            edges.append(f"{nid(par)} --> {nid(p)}")
            for gp in [by_id[x] for x in (par.data.get("father"), par.data.get("mother")) if x in by_id]:
                add(gp)
                edges.append(f"{nid(gp)} --> {nid(par)}")
        if len(parents) == 2:
            edges.append(f"{nid(parents[0])} -.- {nid(parents[1])}")
        for s in rel["siblings"][p.id]:
            add(s)
            sp = [by_id[x] for x in (s.data.get("father"), s.data.get("mother")) if x in by_id and by_id[x] in parents]
            if sp:
                for par in sp:
                    edges.append(f"{nid(par)} --> {nid(s)}")
            else:
                edges.append(f"{nid(p)} --- {nid(s)}")
        for sp in rel["spouses"][p.id]:
            add(sp)
            edges.append(f"{nid(p)} -.- {nid(sp)}")
        for ch in rel["children"][p.id]:
            add(ch)
            edges.append(f"{nid(p)} --> {nid(ch)}")
            other = [by_id[x] for x in (ch.data.get("father"), ch.data.get("mother")) if x in by_id and x != p.id]
            for o in other:
                if o.id in nodes:
                    edges.append(f"{nid(o)} --> {nid(ch)}")
        if len(nodes) == 1:
            return ""
        lines = ["```mermaid", "graph TD"]
        for e in nodes.values():
            lines.append(f'  {nid(e)}["{e.name}"]')
        for ed in dict.fromkeys(edges):
            lines.append(f"  {ed}")
        lines.append("  classDef focus stroke-width:3px")
        lines.append(f"  class {nid(p)} focus")
        if self.cfg.link_style == "wiki":
            lines.append(f"  class {','.join(nid(e) for e in nodes.values())} internal-link")
        lines.append("```")
        return "\n".join(lines)

    # ----------------------------------------------------------- Begriffe
    def render_term(self, t: Entity, ent_by_id: dict[str, Entity], notes: list) -> str:
        L, lay = self.L, self.lay
        path = lay.term_file(t.name)
        n_ot = sum(1 for v in t.occ if BY_NR[v.b].testament == "AT")
        n_nt = len(t.occ) - n_ot
        fm = frontmatter({
            L["k_type"]: L["t_term"],
            L["k_translation"]: self.cfg.translation,
            L["k_aliases"]: [f for f, _ in t.forms.most_common(8) if f != t.name],
            L["k_count"]: len(t.occ),
            "auto": t.auto,
            L["k_tags"]: [L["tag_root"], f"{L['tag_root']}/{L['t_term']}"],
        })
        usage = [
            f"## {L['h_usage']}",
            "",
            f"- **{L['f_total']}:** {len(t.occ)} {('Verse' if self.sl == 'de' else 'verses')} "
            f"({L['in_chapters'].format(n=len({(v.b, v.c) for v in t.occ}))}) · "
            f"{L['ot']}: {n_ot} · {L['nt']}: {n_nt}",
            f"- **{L['f_books']}:** {self.top_books(path, t) or '–'}",
            f"- **{'Wortformen' if self.sl == 'de' else 'Word forms'}:** "
            + ", ".join(f"{f} ({n})" for f, n in t.forms.most_common(10)),
        ]
        if t.data.get("note"):
            usage.insert(2, f"> {t.data['note']}\n")
        if t.occ:
            first = t.occ[0]
            usage += ["", f"### {L['h_first']}", "", f"- {self.vlink(path, first.b, first.c, first.v)} – {self.quote(first, t)}"]
        co = [(ent_by_id[i], n) for i, n in t.cooc.most_common(40) if i in ent_by_id][:15]
        if co:
            usage += ["", f"### {L['h_cooc']}", "", " · ".join(f"{self.elink(path, e)} ({n})" for e, n in co)]
        ex = self.spread(t.occ, 10)
        if ex:
            usage += ["", f"### {L['h_examples']}", ""] + [
                f"- {self.vlink(path, v.b, v.c, v.v)} – {self.quote(v, t)}" for v in ex]
        body_user = f"> [!info]\n> {L['term_hint']}\n\n## {L['h_definition']}\n\n\n"
        return "\n\n".join([
            fm, f"# {t.name}",
            body_user,
            block("usage", "\n".join(usage)),
            block("notes", self.render_entity_notes(path, notes)),
            block("occurrences", f"## {L['h_occurrences']}\n\n" + self.occ_by_book(path, t)),
        ]) + "\n"

    def render_entity_notes(self, path: Path, notes: list) -> str:
        if not notes:
            return ""
        return f"## {self.L['h_notes']}\n\n" + "\n".join(f"- {self.lk.link(path, n.path, n.title)}" for n in notes)

    # ----------------------------------------------------------- Notizen
    def render_note_refs(self, note) -> str:
        if not note.refs:
            return ""
        L = self.L
        lines = [f"## {L['h_linked_refs']}", ""]
        seen = set()
        for r in note.refs:
            if r.verse:
                end = r.verse_end or r.verse
                for vn in range(r.verse, end + 1):
                    v = self.verse_by_key.get((r.book, r.chapter, vn))
                    if v and v.key not in seen:
                        seen.add(v.key)
                        vn = v.v
                        lines.append(f"- {self.vlink(note.path, r.book, r.chapter, vn)} – {self.quote(v)}")
            else:
                lines.append(f"- {self.lk.link(note.path, self.lay.chapter_file(BY_NR[r.book], r.chapter), self.lay.chapter_title(BY_NR[r.book], r.chapter))}")
        return "\n".join(lines)

    # ----------------------------------------------------------- Übersichten
    def render_overview(self, books: list[Book], persons, terms) -> str:
        L, lay = self.L, self.lay
        path = lay.overview_file
        name = self.cfg.translation_name or self.cfg.translation
        out = [
            frontmatter({L["k_type"]: L["t_index"], L["k_translation"]: self.cfg.translation,
                         L["k_tags"]: [L["tag_root"]]}),
            f"# {lay.root.name}",
        ]
        parts = [f"> {L['copyright'].format(name=name)}"]
        for t in ("AT", "NT"):
            bs = [b for b in books if b.testament == t and b.nr in self.chapters]
            if bs:
                parts.append(f"## {L['ot'] if t == 'AT' else L['nt']}\n\n" + " · ".join(
                    self.lk.link(path, lay.book_file(b), b.name(self.tl)) for b in bs))
        parts.append("## " + ("Verzeichnisse" if self.sl == "de" else "Indexes") + "\n\n" + "\n".join([
            f"- {self.lk.link(path, lay.persons_dir / (L['overview'] + '.md'), L['persons'])} ({len(persons)})",
            f"- {self.lk.link(path, lay.terms_dir / (L['overview'] + '.md'), L['terms'])} ({len(terms)})",
            f"- {self.lk.link(path, lay.terms_dir / (L['term_candidates'] + '.md'), L['term_candidates'].lstrip('_'))}",
        ]))
        legend = {
            "de": ["Bibelstelle (automatisch, gepunktet unterstrichen)", "Person", "Begriff", "Notiz", "eigener Link"],
            "en": ["Bible passage (automatic, dotted underline)", "Person", "Term", "Note", "your own link"],
        }["de" if self.sl == "de" else "en"]
        parts.append(("## Linkfarben (Obsidian, Lesemodus)" if self.sl == "de" else "## Link colours (Obsidian, reading view)")
                     + "\n\n" + "\n".join(f"- {x}" for x in [
                         f"🔵 {legend[0]}", f"🟠 {legend[1]}", f"🟢 {legend[2]}", f"🟣 {legend[3]}", f"⚪ {legend[4]}"]))
        out.append(block("overview", "\n\n".join(parts)))
        out.append(f"## {L['h_my_notes']}\n\n")
        return "\n\n".join(out) + "\n"

    def render_entity_index(self, kind: str, ents: list[Entity]) -> tuple[Path, str]:
        L, lay = self.L, self.lay
        d = lay.persons_dir if kind == "person" else lay.terms_dir
        path = d / f"{L['overview']}.md"
        head = f"| {L['f_name']} | {L['f_count']} | {L['f_first']} |" + (" auto |" if kind == "term" else "")
        sep = "|---|---:|---|" + ("---|" if kind == "term" else "")
        rows = [head, sep]
        for e in sorted(ents, key=lambda e: -len(e.occ)):
            first = e.occ[0] if e.occ else None
            row = f"| {self.elink(path, e)} | {len(e.occ)} | {self.vlink(path, first.b, first.c, first.v) if first else '–'} |"
            if kind == "term":
                row += (" ✓ |" if e.auto else "  |")
            rows.append(row)
        title = L["persons"] if kind == "person" else L["terms"]
        text = "\n\n".join([
            frontmatter({L["k_type"]: L["t_index"], L["k_tags"]: [L["tag_root"]]}),
            f"# {title}", block("index", table(rows)),
        ]) + "\n"
        return path, text

    def render_candidates(self, candidates, terms) -> str:
        L = self.L
        path = self.lay.terms_dir / f"{L['term_candidates']}.md"
        names = set()
        for t in terms:
            names |= set(t.forms)
        rows = ["| # | Wort | Anzahl | |" if self.sl == "de" else "| # | Word | Count | |", "|---:|---|---:|---|"]
        for i, (tok, c) in enumerate(candidates[:400], 1):
            rows.append(f"| {i} | {tok} | {c} | {'✅' if tok in names else ''} |")
        return "\n\n".join([
            frontmatter({L["k_type"]: L["t_index"], L["k_tags"]: [L["tag_root"]]}),
            f"# {L['term_candidates'].lstrip('_')}", f"> {L['cand_intro']}",
            block("candidates", "\n".join(rows)),
        ]) + "\n"

    # ----------------------------------------------------------- Ablauf
    def relations(self, persons: list[Entity]) -> dict:
        by_id = {p.id: p for p in persons}
        children, spouses, siblings = defaultdict(list), defaultdict(list), defaultdict(list)
        for p in persons:
            for k in ("father", "mother"):
                if p.data.get(k) in by_id:
                    children[p.data[k]].append(p)
            for s in p.data.get("spouses", []):
                if s in by_id:
                    if by_id[s] not in spouses[p.id]:
                        spouses[p.id].append(by_id[s])
                    if p not in spouses[s]:
                        spouses[s].append(p)
            for s in p.data.get("siblings", []):
                if s in by_id:
                    if by_id[s] not in siblings[p.id]:
                        siblings[p.id].append(by_id[s])
                    if p not in siblings[s]:
                        siblings[s].append(p)
        for p in persons:
            for k in ("father", "mother"):
                par = p.data.get(k)
                if par in by_id:
                    for sib in children[par]:
                        if sib is not p and sib not in siblings[p.id]:
                            siblings[p.id].append(sib)
        return {"children": children, "spouses": spouses, "siblings": siblings, "by_id": by_id}

    def run(self, books: list[Book], download: bool = True) -> None:
        cfg, lay, L = self.cfg, self.lay, self.L
        t0 = time.time()
        self.log(f"Vault:       {cfg.vault}")
        self.log(f"Translation: {cfg.translation} ({cfg.text_lang}) · structure: {cfg.struct_lang}")
        self.log(f"Books:       {len(books)}")
        self.log("1/5 Loading Bible text" + (" (download, ~1 chapter/second, cache is used)" if download else " (from cache)"))
        self.load(books, download)
        if not self.chapters:
            raise SystemExit("No chapters loaded – aborting.")

        self.log("2/5 Analysing people and terms")
        persons, terms, stop = load_entities(DATA_DIR, cfg.meta_dir, cfg.text_lang)
        if not persons:
            self.log(f"  Note: no person data for language '{cfg.text_lang}' (data/persons.{cfg.text_lang}.json)")
        terms, candidates, _ = analyze(self.verses, persons, terms, stop, cfg.auto_terms, cfg.text_lang)
        persons = [p for p in persons if p.occ or p.data.get("keep")]
        terms = [t for t in terms if t.occ]
        ent_by_id = {e.id: e for e in persons + terms}

        self.log("3/5 Reading notes")
        obsidian.ensure_notes(lay, cfg)
        name_map = {}
        patterns = {}
        for e in persons + terms:
            fname = self.efile(e).stem
            name_map[fname.lower()] = fname
            name_map[e.name.lower()] = fname
            if not e.auto:
                names = [e.name.split(" (")[0]] + [a if isinstance(a, str) else a["name"] for a in e.data.get("aliases", [])]
                pat = "|".join(re.escape(n) for n in names)
                if e.kind == "term" and e.data.get("patterns"):
                    pat = "|".join(e.data["patterns"])
                patterns[fname] = re.compile(rf"(?<![\w])(?:{pat})(?![\w])")
        # Kapitel müssen für die Notiz-Erkennung existieren: erst Kapitel schreiben, dann Notizen auswerten
        notes = collect_notes(lay, books, name_map, patterns) if self._chapters_exist(books) else []

        self.log("4/5 Writing files")
        self.write_all(books, persons, terms, candidates, ent_by_id, notes)
        # Beim allerersten Build existierten die Kapitel noch nicht -> Notizen jetzt verknüpfen
        if not notes:
            notes = collect_notes(lay, books, name_map, patterns)
            if notes:
                self.write_notes_only(books, persons, terms, notes)
        self.cleanup()

        self.log("5/5 Obsidian settings")
        if cfg.obsidian:
            obsidian.write_config(lay, cfg, persons, terms)
        cfg.save()
        self.log(f"Done in {time.time() - t0:.0f}s · {self.written} files written/updated")
        self.log(f"Open this folder as a vault in Obsidian: {cfg.vault}")

    def _chapters_exist(self, books) -> bool:
        for b in books:
            if b.nr in self.chapters and self.lay.chapter_file(b, 1).exists():
                return True
        return False

    def write_all(self, books, persons, terms, candidates, ent_by_id, notes) -> None:
        lay = self.lay
        notes_idx = chapter_note_index(notes)
        ent_notes = entity_note_index(notes)
        order = [(b, ch["chapter"]) for b in books if b.nr in self.chapters for ch in self.chapters[b.nr]]
        pos = {k: i for i, k in enumerate((b.nr, c) for b, c in order)}
        for b in books:
            if b.nr not in self.chapters:
                continue
            chs = self.chapters[b.nr]
            for ch in chs:
                i = pos[(b.nr, ch["chapter"])]
                prev_c = order[i - 1] if i > 0 else None
                next_c = order[i + 1] if i + 1 < len(order) else None
                self.write(lay.chapter_file(b, ch["chapter"]), self.render_chapter(b, ch, prev_c, next_c, notes_idx))
            top = Counter()
            for p in persons:
                n = sum(1 for v in p.occ if v.b == b.nr)
                if n:
                    top[p] = n
            self.write(lay.book_file(b), self.render_book(b, chs, [p for p, _ in top.most_common(20)]))
        rel = self.relations(persons)
        for p in persons:
            self.write(lay.person_file(p.name), self.render_person(p, rel["by_id"], rel, ent_notes.get(self.efile(p).stem, [])))
        for t in terms:
            self.write(lay.term_file(t.name), self.render_term(t, ent_by_id, ent_notes.get(self.efile(t).stem, [])))
        for kind, ents in (("person", persons), ("term", terms)):
            path, text = self.render_entity_index(kind, ents)
            self.write(path, text)
        self.write(lay.terms_dir / f"{self.L['term_candidates']}.md", self.render_candidates(candidates, terms))
        self.write(lay.overview_file, self.render_overview(books, persons, terms))
        for n in notes:
            from .mdio import replace_block
            if replace_block(n.path, "refs", self.render_note_refs(n)):
                self.written += 1

    def write_notes_only(self, books, persons, terms, notes) -> None:
        from .mdio import replace_block
        notes_idx = chapter_note_index(notes)
        ent_notes = entity_note_index(notes)
        for b in books:
            for ch in self.chapters.get(b.nr, []):
                f = self.lay.chapter_file(b, ch["chapter"])
                if replace_block(f, "notes", self.render_chapter_notes(f, notes_idx.get((b.nr, ch["chapter"]), []))):
                    self.written += 1
        for e in persons + terms:
            f = self.efile(e)
            if replace_block(f, "notes", self.render_entity_notes(f, ent_notes.get(f.stem, []))):
                self.written += 1
        for n in notes:
            if replace_block(n.path, "refs", self.render_note_refs(n)):
                self.written += 1


def build(cfg: Config, log=print, offline: bool = False) -> None:
    books = select_books(cfg.books)
    if offline:
        cached = {b.nr for b in books_in_cache(cfg)}
        books = [b for b in books if b.nr in cached]
    Builder(cfg, log, offline=offline).run(books, download=not offline)


def link(cfg: Config, log=print) -> None:
    """Schnell: Notizen neu verknüpfen (ohne Download, nur geänderte Dateien werden geschrieben)."""
    build(cfg, log, offline=True)
