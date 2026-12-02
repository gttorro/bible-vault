---
type: note
refs:
  - "John 3:16"
  - "Genesis 1"
persons: []
terms: []
tags:
  - note
---

# Welcome

This is an example note. Notes are plain Markdown files in this folder.

**How notes get linked to the Bible:**

- List passages in the frontmatter under `refs:`, e.g. `"Rom 8:28"` or `"Psalm 23"`.
- Or just write them in the text: Rom 5:8 is a good example.
- Or link directly: `[[John 3]]` (chapter) or `[[John 3#^v16]]` (verse) – use the chapter
  names of your translation.
- People and terms: list them under `persons:` / `terms:`, link them (`[[Abraham]]`)
  or simply mention them – e.g. Abraham.

Then run `python setup.py link` in the repo folder. The note then shows up in the
chapters, people and term pages it relates to; the linked passages with their text
appear at the bottom of this note.

