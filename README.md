# bible-vault

A blueprint for building a **local Bible as an interlinked Markdown collection**: chapters, people,
terms and your own notes, all linked to each other. Works great with [Obsidian](https://obsidian.md),
but also with any other Markdown tool (VS Code, Typora, Zettlr, Logseq, …).

> **This repo contains the blueprint, not the result.**
> Everyone downloads the Bible text themselves from [bibleserver.com](https://www.bibleserver.com)
> and builds their own private vault locally. That keeps the repo freely shareable.

---

## Quick start

Requirement: **Python 3.9+** – no other packages needed.

```bash
git clone https://github.com/gttorro/bible-vault.git
cd bible-vault
python setup.py
```

The setup asks:

| Question | Default |
|---|---|
| Target folder for the vault | `./vault` |
| Translation (abbreviation as on bibleserver.com) | `HFA` |
| **Structure language** (folders, labels, headings) `de` / `en` | *language of the translation* |
| Books (`all`, `OT`, `NT` or e.g. `John,Rom`) | `all` |
| Link style: `wiki` (Obsidian) or `markdown` (works everywhere) | `wiki` |
| Create Obsidian settings (link colours, templates) | yes |

Then open the target folder as a vault in Obsidian – done.

The first download of the whole Bible takes about **20–25 minutes** (1,189 chapters, politely one
request per second). Everything is cached: you can stop and restart at any time, and later rebuilds
need no network.

### Non-interactive

```bash
python setup.py build --vault ./vault --translation HFA --lang de --books all
python setup.py build --books NT --lang en          # NT only, English structure
python setup.py build --offline                     # rebuild from cache only
python setup.py link                                # re-link your notes (offline)
```

More options: `python setup.py build --help`
(`--autolink first|all|none`, `--auto-terms 100`, `--no-crossrefs`, `--link-style markdown`, …)

---

## What gets built

Shown with the German structure (`--lang de`, the default for HFA):

```
vault/
├─ .obsidian/                     (optional: link colours, graph colours, templates folder)
├─ .bible-vault/                  (config + download cache, hidden in Obsidian)
└─ Die Bibel - HFA (DE)/
   ├─ _Übersicht.md               start page: all books, indexes, colour legend
   ├─ Altes Testament/            Old Testament
   │  └─ 01 1. Mose/
   │     ├─ 1. Mose (Buch).md     book overview: author, chapters with section headings
   │     ├─ 1. Mose 1.md          one chapter = one file
   │     └─ …
   ├─ Neues Testament/            New Testament
   ├─ Begriffe/                   Terms
   │  ├─ _Übersicht.md
   │  ├─ _Häufigkeitsliste.md     most frequent words – candidates for new terms
   │  └─ Gnade.md …
   ├─ Personen/                   People
   │  ├─ _Übersicht.md
   │  └─ Abraham.md …
   └─ Notizen/                    Notes – your space
      ├─ _Vorlagen/Notiz.md
      └─ Willkommen.md
```

With `--lang en`, folders and labels are English (`The Bible - HFA (DE)`, `Old Testament`,
`People`, `Terms`, `Notes`, …). Book names, people and terms always follow the language of the
translation, because they must match the text.

### Chapters

```markdown
---
typ: kapitel                  # type: chapter
uebersetzung: HFA             # translation
testament: Altes Testament
buch: 1. Mose                 # book
buch_nr: 1
kapitel: 12                   # chapter
verse: 20
autor: Mose (traditionell)    # author
personen: ["[[…/Personen/Abraham|Abraham]]", …]
begriffe: ["[[…/Begriffe/Segen|Segen]]", …]
aliases: ["1Mo 12"]
tags: [bibel, bibel/at, bibel/buch/1-mose]
quelle: https://www.bibleserver.com/HFA/Genesis12
---
# 1. Mose 12
‹ 1. Mose 11 · 1. Mose · 1. Mose 13 ›

### Gott beruft Abram
**1** Der HERR sagte zu [[…|Abram]]: … ^v1
…
## People in this chapter       Abraham (12) · Sara (6) · Lot (3) …
## Terms in this chapter        Segen (4) · …
> [!quote]- Cross references
## Notes                        ← your notes that refer to this chapter
## My notes                     ← free space for you
```

- Every verse has an anchor (`^v16`) → linkable as `[[Johannes 3#^v16]]`.
- The alias `Joh 3` makes `[[Joh 3]]` a valid link too.
- People and terms are linked automatically in the text (default: first occurrence per chapter;
  not "Gott"/"HERR" – that would be too much).
- Verses that the translation combines (e.g. "4-5") are handled: links to verse 5 land on the
  combined verse.

### People

One page per person with a **profile** (parents, spouses, siblings, children, first mention, number
of mentions, top books), **summary**, **family tree** (Mermaid diagram, clickable in Obsidian),
**key passages** with verse text, and all **occurrences** by book/chapter.

The person data (`data/persons.de.json`) is taken from the Bible text only; every relationship and
summary comes with references. People with the same name (Maria, Johannes, Josef, Jakobus,
Herodes, …) are told apart by scopes, e.g. "Johannes" in Mk 1:1-14 = the Baptist, in Mk 1:19 = the
apostle.

### Terms

Two sources:

1. **Curated terms** (`data/terms.de.json`): faith, grace, covenant, kingdom of God, … with all word
   forms. Takes translation specifics into account (e.g. HFA's "Gottes neue Welt" = kingdom of God,
   "HERR" = the divine name).
2. **Automatic**: the *N* most frequent capitalised words in the text (default 100) – excluding
   sentence starts and people, with simple inflections (incl. umlaut plurals) grouped together.

The "definition by usage" is generated from the text itself: frequency (total, OT/NT, top books),
word forms, first mention, **often in the same verse as** (other terms/people), example passages
spread across the whole Bible, and all occurrences. Above that there is room for your own
definition.

### Notes – your own pages that link themselves

Just create a new file in the notes folder (Obsidian puts new pages there automatically; template in
`_Vorlagen/` / `_Templates/`). A note refers to everything it mentions:

```markdown
---
bezug: ["Röm 8,28", "1. Mose 50,20"]      # refs: […] with English structure
personen: [Josef (Sohn Jakobs)]           # persons: […]
begriffe: [Hoffnung]                      # terms: […]
---
# God turns it to good
As in Joh 16,33 … [[Psalm 23]] … [[Abraham]] …
```

Detected: passages in the frontmatter, passage references in the text (`Joh 3,16`, `John 3:16`,
`1. Mose 1`, `Ps 23,1-4`), links to chapters/verses, people/terms in the frontmatter, links to them,
and plain mentions of their names. Code spans are ignored.

Then run:

```bash
python setup.py link
```

→ The note appears in the **Notes** section of the chapters it refers to (with verse numbers) and on
the people and term pages; the note itself gets a **Linked passages** section with the verse text.

### Link colours (Obsidian)

The CSS snippet `.obsidian/snippets/bible-vault.css` is generated and enabled automatically:

| Colour | Meaning |
|---|---|
| 🔵 blue, dotted | automatic link to a Bible passage |
| 🟠 orange | person (automatic links dotted, your own links solid) |
| 🟢 green | term |
| 🟣 purple | note |
| ⚪ grey | any other link of your own |

Colours apply in reading view. To customise, add your own snippet next to it and override the
variables `--bv-bible`, `--bv-person`, `--bv-term`, `--bv-note`, `--bv-own`.
The graph view colours people, terms and notes as well.

### Rebuild without losing anything

Generated content sits between invisible markers:

```markdown
<!-- bv:begin text -->
…
<!-- bv:end text -->
```

**Everything outside these blocks is yours** and survives every rebuild – so do your own frontmatter
fields. Write your thoughts under "My notes" / "Definition (your own)", not into the Bible text.
Pages the build no longer produces (e.g. changed automatic terms) are removed only if they contain
nothing of your own; otherwise they are kept and reported. A rebuild with no changes writes 0 files.

### Your own people and terms

Without touching the repo: create `.bible-vault/persons.json` or `.bible-vault/terms.json` in the
vault (same format as in `data/`). Entries with the same `id` override the shipped ones,
`{"id": "…", "remove": true}` removes one. Then run `python setup.py build --offline`.

```json
[
  {"id": "noah", "summary": "My own summary …"},
  {"id": "bethlehem", "name": "Bethlehem", "patterns": ["Bethlehem\\w*"]}
]
```

Person fields: `id`, `name`, `aliases` (also `{"name": "Maria", "scope": ["Lk 1"]}`), `scope`,
`father`, `mother`, `spouses`, `siblings`, `summary`, `refs`, `family_refs`, `match_name`,
`no_name_match`, `autolink`.
Term fields: `id`, `name`, `patterns` (regex), `note`, `autolink`.

---

## Web or local?

**Local** is the right start: Markdown files are independent of any tool, work offline and belong to
you. Obsidian adds backlinks, graph, search, properties and Mermaid out of the box.

A **website** is technically easy – the same folder can be rendered with static site generators
such as [Quartz](https://quartz.jzhao.xyz/) (understands wiki links) or MkDocs (use
`--link-style markdown`). **But:** most translations – including HFA – are copyrighted. A public
website with the Bible text is not allowed without a licence. Private use (local, your own network,
password-protected for yourself) is fine.

## Legal

- This repo contains **no Bible text**, only code and its own metadata (people, terms).
- *Hoffnung für alle®* – Copyright © 1983, 1996, 2002, 2015 by Biblica, Inc. The generated vault is
  for **personal use only**. Do not publish or redistribute it.
- The downloader is polite to bibleserver.com: 1 request/second, caching, a clear User-Agent.
  Please respect the [bibleserver.com terms of use](https://www.bibleserver.com).
- Footnotes are not included (the site only delivers them encrypted); they are reachable online via
  the `quelle`/`source` link of every chapter.

## Limitations

- Person detection is name-based: for people sharing a name outside the defined scopes, a mention
  may be missing or attributed wrongly. Improve it via `scope` in the data.
- Automatic terms are a heuristic (capitalisation); places and peoples show up there too.
- Tested with HFA (all 66 books, 1,189 chapters). Other translations should work (same page
  structure); person/term data currently exists in German only (`data/*.de.json`).

## Repo layout

```
setup.py                 entry point (interactive / build / link)
biblevault/
  books.py               66 books: names DE/EN, abbreviations, author, testament
  source.py              download + parser + cache (bibleserver.com)
  entities.py            find people/terms, discover frequent terms
  build.py               generate Markdown
  notes.py               read notes and link them
  mdio.py                links, frontmatter, managed blocks
  obsidian.py            CSS snippet, graph colours, templates
  i18n.py                labels DE/EN
  layout.py              folder structure, configuration
data/
  translations.json      known translations
  persons.de.json        people with family and references
  terms.de.json          curated terms
  stopwords.de.txt       words that are never a term
templates/de|en/         note template and example note
```
