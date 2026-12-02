---
typ: notiz
bezug:
  - "Joh 3,16"
  - "1. Mose 1"
personen: []
begriffe:
  - Liebe
tags:
  - notiz
---

# Willkommen

Das ist eine Beispielnotiz. Notizen sind ganz normale Markdown-Dateien in diesem Ordner.

**So werden Notizen mit der Bibel verknüpft:**

- Im Frontmatter unter `bezug:` Stellen eintragen, z.B. `"Röm 8,28"` oder `"Psalm 23"`.
- Oder einfach im Text schreiben: Röm 5,8 erklärt, wie Gott seine Liebe zeigt.
- Oder direkt verlinken: `[[Joh 3]]` (Kapitel) bzw. `[[Johannes 3#^v16]]` (Vers).
- Personen und Begriffe: unter `personen:` / `begriffe:` eintragen, verlinken (`[[Abraham]]`)
  oder einfach erwähnen – z.B. Abraham.

Danach im Repo-Ordner `python setup.py link` ausführen. Die Notiz erscheint dann
in den betroffenen Kapiteln, Personen- und Begriffsseiten; hier unten erscheinen die
verknüpften Bibelstellen mit Text.

