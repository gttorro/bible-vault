#!/usr/bin/env python3
"""bible-vault – builds a local Markdown Bible (Obsidian-friendly).

    python setup.py                 interactive (asks translation, language, folder, ...)
    python setup.py build [opts]    build / update without questions
    python setup.py link  [--vault] re-link your notes (offline)

Needs only Python 3.9+ (no extra packages).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Please use Python 3.9 or newer.")

# Windows console: print umlauts safely
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, str(Path(__file__).resolve().parent))

from biblevault import build as builder  # noqa: E402
from biblevault.books import select_books  # noqa: E402
from biblevault.layout import DATA_DIR, Config  # noqa: E402

DEFAULT_VAULT = Path(__file__).resolve().parent / "vault"


def translations() -> dict:
    return json.loads((DATA_DIR / "translations.json").read_text(encoding="utf-8"))


def ask(prompt: str, default: str = "") -> str:
    d = f" [{default}]" if default else ""
    try:
        ans = input(f"{prompt}{d}: ").strip()
    except EOFError:
        ans = ""
    return ans or default


def make_config(vault: Path, code: str, struct_lang: str | None, **kw) -> Config:
    tr = translations().get(code.upper()) or translations().get(code)
    if tr:
        code = next(k for k in translations() if k.upper() == code.upper())
        text_lang = tr["lang"]
        name = tr["name"]
    else:
        print(f"Note: '{code}' is not in data/translations.json – assuming language 'de'.")
        text_lang, name = kw.pop("text_lang", None) or "de", code
    kw.pop("text_lang", None)
    sl = (struct_lang or text_lang).lower()
    if sl not in ("de", "en"):
        sl = "en"
    return Config(vault=vault.resolve(), translation=code, text_lang=text_lang, struct_lang=sl,
                  translation_name=name, **kw)


def interactive() -> Config:
    print("=" * 60)
    print(" bible-vault – Setup")
    print("=" * 60)
    trs = translations()
    vault = Path(ask("Target folder for the vault", str(DEFAULT_VAULT))).expanduser()

    existing = sorted((vault / ".bible-vault").glob("config-*.json")) if vault.exists() else []
    if existing:
        print("\nExisting configuration found:")
        for f in existing:
            print("  -", f.stem.replace("config-", ""))
        if ask("Update using it? (y/n)", "y").lower() in ("j", "y", "ja", "yes"):
            return Config.load(existing[0])

    print("\nTranslations (abbreviation as on bibleserver.com):")
    for k, v in trs.items():
        mark = "" if v.get("tested") else "  (untested)"
        print(f"  {k:6} {v['name']} [{v['lang']}]{mark}")
    code = ask("Translation", "HFA")
    tl = (trs.get(code) or {}).get("lang", "de")

    print("\nStructure language (folders, labels, headings)")
    print("  de = German, en = English. Empty = language of the translation.")
    sl = ask("Structure language (de/en)", tl)

    print("\nBooks: 'all', 'OT', 'NT' or a list, e.g. 'John,Rom,Gen'")
    books = ask("Books", "all")
    n = sum(b.chapters_hint for b in select_books(books))
    print(f"  -> about {n} chapters, first download about {max(1, round(n * 1.1 / 60))} min (1 request/second, cached)")

    style = ask("Link style: wiki (Obsidian) or markdown (works everywhere)", "wiki")
    obs = ask("Create Obsidian settings (link colours, templates)? (y/n)", "y").lower() in ("j", "y", "ja", "yes")
    return make_config(vault, code, sl, books=books, link_style=style if style in ("wiki", "markdown") else "wiki",
                       obsidian=obs)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="bible-vault – build a local Markdown Bible")
    sub = ap.add_subparsers(dest="cmd")

    b = sub.add_parser("build", help="build/update the vault (no questions)")
    b.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    b.add_argument("--translation", "-t", default=None, help="e.g. HFA")
    b.add_argument("--lang", "-l", default=None, help="structure language de|en (default: language of the translation)")
    b.add_argument("--books", "-b", default=None, help="all | OT | NT | John,Rom,...")
    b.add_argument("--link-style", choices=["wiki", "markdown"], default=None)
    b.add_argument("--autolink", choices=["first", "all", "none"], default=None,
                   help="link people/terms in the text: first occurrence per chapter (default), all, none")
    b.add_argument("--auto-terms", type=int, default=None, help="number of automatically detected frequent terms (default 100)")
    b.add_argument("--no-crossrefs", action="store_true", help="omit cross references")
    b.add_argument("--no-obsidian", action="store_true", help="do not create .obsidian settings")
    b.add_argument("--delay", type=float, default=None, help="seconds between requests (default 1.0)")
    b.add_argument("--offline", action="store_true", help="use the cache only, download nothing")

    lk = sub.add_parser("link", help="re-link your notes (offline)")
    lk.add_argument("--vault", type=Path, default=DEFAULT_VAULT)

    args = ap.parse_args(argv)

    if args.cmd is None:
        cfg = interactive()
        print()
        builder.build(cfg)
        return

    vault = args.vault.expanduser().resolve()
    configs = sorted((vault / ".bible-vault").glob("config-*.json"))

    if args.cmd == "link":
        if not configs:
            sys.exit(f"No vault found in {vault}. Run 'python setup.py' first.")
        for f in configs:
            builder.link(Config.load(f))
        return

    # build
    cfg = None
    if args.translation is None and configs:
        cfg = Config.load(configs[0])
    elif args.translation:
        f = vault / ".bible-vault" / f"config-{args.translation}.json"
        if f.exists():
            cfg = Config.load(f)
    if cfg is None:
        cfg = make_config(vault, args.translation or "HFA", args.lang)
    if args.lang:
        cfg.struct_lang = args.lang if args.lang in ("de", "en") else "en"
    for attr, val in (("books", args.books), ("link_style", args.link_style), ("autolink", args.autolink),
                      ("auto_terms", args.auto_terms), ("delay", args.delay)):
        if val is not None:
            setattr(cfg, attr, val)
    if args.no_crossrefs:
        cfg.crossrefs = False
    if args.no_obsidian:
        cfg.obsidian = False
    builder.build(cfg, offline=args.offline)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAborted. Chapters already downloaded stay in the cache – just start again.")
