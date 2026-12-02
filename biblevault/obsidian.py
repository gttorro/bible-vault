"""Optionale Obsidian-Extras: Linkfarben (CSS-Snippet), Graph-Farben, Notiz-Vorlage.

Alles hier ist "nice to have" – der Vault ist reines Markdown und funktioniert
auch ohne Obsidian (VS Code, Typora, Logseq, Zettlr, GitHub, ...).
Bestehende Obsidian-Einstellungen werden nie überschrieben, nur ergänzt.
"""

from __future__ import annotations

import json
from pathlib import Path

from .layout import TEMPLATE_DIR, Config, Layout

COLORS = {  # hell / dunkel
    "bible": ("#3d6fb6", "#7aa7e8"),
    "person": ("#c25a00", "#f0a05a"),
    "term": ("#1e8a6e", "#5fd1ae"),
    "note": ("#8a3fb0", "#c792ea"),
    "own": ("#5a5a5a", "#c8c8c8"),
}


def _css_str(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def build_css(lay: Layout, persons, terms) -> str:
    root = _css_str(lay.rel(lay.root))
    pdir = _css_str(lay.rel(lay.persons_dir))
    tdir = _css_str(lay.rel(lay.terms_dir))
    ndir = _css_str(lay.rel(lay.notes_dir))
    sel = ".markdown-rendered a.internal-link"

    def by_names(ents):
        out = []
        for e in ents:
            n = _css_str(lay.person_file(e.name).stem if e.kind == "person" else lay.term_file(e.name).stem)
            out += [f'{sel}[data-href="{n}" i]', f'{sel}[data-href^="{n}#" i]']
        return out

    light = "\n".join(f"  --bv-{k}: {v[0]};" for k, v in COLORS.items())
    dark = "\n".join(f"  --bv-{k}: {v[1]};" for k, v in COLORS.items())
    person_sel = ",\n".join([f'{sel}[data-href^="{pdir}/"]'] + by_names(persons))
    term_sel = ",\n".join([f'{sel}[data-href^="{tdir}/"]'] + by_names(terms))
    return f"""/* bible-vault – Linkfarben. Automatisch erzeugt, wird bei jedem Build überschrieben.
   Anpassen: eigene Datei daneben legen (z.B. my-colors.css) und die Variablen dort überschreiben.

   Bibelstelle (auto) · Person · Begriff · Notiz · eigener Link
   Automatisch erzeugte Links (voller Pfad in den Bibel-Ordner) sind gepunktet unterstrichen,
   selbst geschriebene Links durchgezogen. Gilt im Lesemodus. */

body {{
{light}
}}
.theme-dark {{
{dark}
}}

/* eigene Links (alles, was nicht unten genauer zugeordnet ist) */
{sel} {{ color: var(--bv-own); }}

/* automatisch erzeugte Links */
{sel}[data-href^="{root}/"] {{
  color: var(--bv-bible);
  text-decoration-style: dotted;
}}

/* Personen */
{person_sel} {{ color: var(--bv-person); }}

/* Begriffe */
{term_sel} {{ color: var(--bv-term); }}

/* Notizen */
{sel}[data-href^="{ndir}/"] {{ color: var(--bv-note); }}

/* Versnummern in Kapiteln etwas dezenter */
.bible-chapter p > strong:first-child {{ color: var(--text-faint); font-size: 0.8em; }}

/* Steuer-Kommentare (<!-- bv:begin … -->) im Live-Preview ausblenden.
   Steht der Cursor in der Zeile, wird sie wieder angezeigt (zum Bearbeiten). */
.markdown-source-view.is-live-preview .cm-line:not(.cm-active):has(> .cm-comment):not(:has(> :not(.cm-comment))) {{
  display: none;
}}
"""


def _rgb(hexcol: str) -> int:
    return int(hexcol.lstrip("#"), 16)


def _merge_json(path: Path, update) -> None:
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return  # fremde/kaputte Datei nicht anfassen
    new = update(data)
    if new is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")


def write_config(lay: Layout, cfg: Config, persons, terms) -> None:
    obs = cfg.vault / ".obsidian"
    snip = obs / "snippets" / "bible-vault.css"
    snip.parent.mkdir(parents=True, exist_ok=True)
    snip.write_text(build_css(lay, persons, terms), encoding="utf-8")

    def appearance(d):
        en = d.setdefault("enabledCssSnippets", [])
        if "bible-vault" not in en:
            en.append("bible-vault")
        return d

    _merge_json(obs / "appearance.json", appearance)

    def app(d):
        if d:
            return None  # vorhandene Einstellungen respektieren
        return {
            "newFileLocation": "folder",
            "newFileFolderPath": lay.rel(lay.notes_dir),
            "useMarkdownLinks": cfg.link_style == "markdown",
            "alwaysUpdateLinks": True,
        }

    _merge_json(obs / "app.json", app)

    def templates(d):
        if d:
            return None
        return {"folder": lay.rel(lay.templates_dir)}

    _merge_json(obs / "templates.json", templates)

    def graph(d):
        groups = d.setdefault("colorGroups", [])
        have = {g.get("query") for g in groups}
        for q, col in (
            (f'path:"{lay.rel(lay.persons_dir)}"', COLORS["person"][0]),
            (f'path:"{lay.rel(lay.terms_dir)}"', COLORS["term"][0]),
            (f'path:"{lay.rel(lay.notes_dir)}"', COLORS["note"][0]),
        ):
            if q not in have:
                groups.append({"query": q, "color": {"a": 1, "rgb": _rgb(col)}})
        return d

    _merge_json(obs / "graph.json", graph)


def ensure_notes(lay: Layout, cfg: Config) -> None:
    """Notizen-Ordner mit Vorlage und Beispielnotiz anlegen (nur beim ersten Mal)."""
    lang = "de" if cfg.struct_lang == "de" else "en"
    first = not lay.notes_dir.exists()
    lay.templates_dir.mkdir(parents=True, exist_ok=True)
    for src in (TEMPLATE_DIR / lang).glob("*.md"):
        if src.name.startswith("example-"):
            continue
        dst = lay.templates_dir / src.name
        if not dst.exists():
            dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    if first:
        for src in (TEMPLATE_DIR / lang).glob("example-*.md"):
            dst = lay.notes_dir / src.name.removeprefix("example-")
            if not dst.exists():
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
