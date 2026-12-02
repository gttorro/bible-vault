"""Kanon: 66 Bücher (protestantischer Kanon, Nummerierung wie bibleserver.com).

- slug wird für die URL auf bibleserver.com benutzt (englische Namen funktionieren
  für alle Übersetzungen).
- chapters_hint ist nur ein Richtwert für die Fortschrittsanzeige; die tatsächliche
  Kapitelzahl wird beim Download ermittelt (z.B. Joel 3 vs. 4, Maleachi 3 vs. 4).
- Autor = traditionelle Zuschreibung bzw. Selbstangabe im Text; "unbekannt", wo der Text
  keinen Verfasser nennt.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Book:
    nr: int
    testament: str  # "AT" | "NT"
    slug: str
    name_de: str
    name_en: str
    abbr_de: str
    abbr_en: str
    author_de: str
    author_en: str
    chapters_hint: int

    def name(self, lang: str) -> str:
        return self.name_de if lang == "de" else self.name_en

    def abbr(self, lang: str) -> str:
        return self.abbr_de if lang == "de" else self.abbr_en

    def author(self, lang: str) -> str:
        return self.author_de if lang == "de" else self.author_en


_RAW = [
    (1, "AT", "Genesis", "1. Mose", "Genesis", "1Mo", "Gen", "Mose (traditionell)", "Moses (traditional)", 50),
    (2, "AT", "Exodus", "2. Mose", "Exodus", "2Mo", "Exod", "Mose (traditionell)", "Moses (traditional)", 40),
    (3, "AT", "Leviticus", "3. Mose", "Leviticus", "3Mo", "Lev", "Mose (traditionell)", "Moses (traditional)", 27),
    (4, "AT", "Numbers", "4. Mose", "Numbers", "4Mo", "Num", "Mose (traditionell)", "Moses (traditional)", 36),
    (5, "AT", "Deuteronomy", "5. Mose", "Deuteronomy", "5Mo", "Deut", "Mose (traditionell)", "Moses (traditional)", 34),
    (6, "AT", "Joshua", "Josua", "Joshua", "Jos", "Josh", "unbekannt (trad. Josua)", "unknown (trad. Joshua)", 24),
    (7, "AT", "Judges", "Richter", "Judges", "Ri", "Judg", "unbekannt", "unknown", 21),
    (8, "AT", "Ruth", "Rut", "Ruth", "Rut", "Ruth", "unbekannt", "unknown", 4),
    (9, "AT", "1Samuel", "1. Samuel", "1 Samuel", "1Sam", "1Sam", "unbekannt", "unknown", 31),
    (10, "AT", "2Samuel", "2. Samuel", "2 Samuel", "2Sam", "2Sam", "unbekannt", "unknown", 24),
    (11, "AT", "1Kings", "1. Könige", "1 Kings", "1Kön", "1Kgs", "unbekannt", "unknown", 22),
    (12, "AT", "2Kings", "2. Könige", "2 Kings", "2Kön", "2Kgs", "unbekannt", "unknown", 25),
    (13, "AT", "1Chronicles", "1. Chronik", "1 Chronicles", "1Chr", "1Chr", "unbekannt (trad. Esra)", "unknown (trad. Ezra)", 29),
    (14, "AT", "2Chronicles", "2. Chronik", "2 Chronicles", "2Chr", "2Chr", "unbekannt (trad. Esra)", "unknown (trad. Ezra)", 36),
    (15, "AT", "Ezra", "Esra", "Ezra", "Esr", "Ezra", "Esra (traditionell)", "Ezra (traditional)", 10),
    (16, "AT", "Nehemiah", "Nehemia", "Nehemiah", "Neh", "Neh", "Nehemia", "Nehemiah", 13),
    (17, "AT", "Esther", "Ester", "Esther", "Est", "Esth", "unbekannt", "unknown", 10),
    (18, "AT", "Job", "Hiob", "Job", "Hi", "Job", "unbekannt", "unknown", 42),
    (19, "AT", "Psalms", "Psalmen", "Psalms", "Ps", "Ps", "David u. a.", "David et al.", 150),
    (20, "AT", "Proverbs", "Sprüche", "Proverbs", "Spr", "Prov", "Salomo u. a.", "Solomon et al.", 31),
    (21, "AT", "Ecclesiastes", "Prediger", "Ecclesiastes", "Pred", "Eccl", "der Prediger (trad. Salomo)", "the Preacher (trad. Solomon)", 12),
    (22, "AT", "Song of Songs","Hoheslied", "Song of Songs", "Hld", "Song", "Salomo (traditionell)", "Solomon (traditional)", 8),
    (23, "AT", "Isaiah", "Jesaja", "Isaiah", "Jes", "Isa", "Jesaja", "Isaiah", 66),
    (24, "AT", "Jeremiah", "Jeremia", "Jeremiah", "Jer", "Jer", "Jeremia", "Jeremiah", 52),
    (25, "AT", "Lamentations", "Klagelieder", "Lamentations", "Kla", "Lam", "unbekannt (trad. Jeremia)", "unknown (trad. Jeremiah)", 5),
    (26, "AT", "Ezekiel", "Hesekiel", "Ezekiel", "Hes", "Ezek", "Hesekiel", "Ezekiel", 48),
    (27, "AT", "Daniel", "Daniel", "Daniel", "Dan", "Dan", "Daniel (traditionell)", "Daniel (traditional)", 12),
    (28, "AT", "Hosea", "Hosea", "Hosea", "Hos", "Hos", "Hosea", "Hosea", 14),
    (29, "AT", "Joel", "Joel", "Joel", "Joe", "Joel", "Joel", "Joel", 4),
    (30, "AT", "Amos", "Amos", "Amos", "Am", "Amos", "Amos", "Amos", 9),
    (31, "AT", "Obadiah", "Obadja", "Obadiah", "Obd", "Obad", "Obadja", "Obadiah", 1),
    (32, "AT", "Jonah", "Jona", "Jonah", "Jon", "Jonah", "unbekannt", "unknown", 4),
    (33, "AT", "Micah", "Micha", "Micah", "Mi", "Mic", "Micha", "Micah", 7),
    (34, "AT", "Nahum", "Nahum", "Nahum", "Nah", "Nah", "Nahum", "Nahum", 3),
    (35, "AT", "Habakkuk", "Habakuk", "Habakkuk", "Hab", "Hab", "Habakuk", "Habakkuk", 3),
    (36, "AT", "Zephaniah", "Zefanja", "Zephaniah", "Zef", "Zeph", "Zefanja", "Zephaniah", 3),
    (37, "AT", "Haggai", "Haggai", "Haggai", "Hag", "Hag", "Haggai", "Haggai", 2),
    (38, "AT", "Zechariah", "Sacharja", "Zechariah", "Sach", "Zech", "Sacharja", "Zechariah", 14),
    (39, "AT", "Malachi", "Maleachi", "Malachi", "Mal", "Mal", "Maleachi", "Malachi", 3),
    (40, "NT", "Matthew", "Matthäus", "Matthew", "Mt", "Matt", "Matthäus (traditionell)", "Matthew (traditional)", 28),
    (41, "NT", "Mark", "Markus", "Mark", "Mk", "Mark", "Markus (traditionell)", "Mark (traditional)", 16),
    (42, "NT", "Luke", "Lukas", "Luke", "Lk", "Luke", "Lukas (traditionell)", "Luke (traditional)", 24),
    (43, "NT", "John", "Johannes", "John", "Joh", "John", "Johannes (traditionell)", "John (traditional)", 21),
    (44, "NT", "Acts", "Apostelgeschichte", "Acts", "Apg", "Acts", "Lukas (traditionell)", "Luke (traditional)", 28),
    (45, "NT", "Romans", "Römer", "Romans", "Röm", "Rom", "Paulus", "Paul", 16),
    (46, "NT", "1Corinthians", "1. Korinther", "1 Corinthians", "1Kor", "1Cor", "Paulus", "Paul", 16),
    (47, "NT", "2Corinthians", "2. Korinther", "2 Corinthians", "2Kor", "2Cor", "Paulus", "Paul", 13),
    (48, "NT", "Galatians", "Galater", "Galatians", "Gal", "Gal", "Paulus", "Paul", 6),
    (49, "NT", "Ephesians", "Epheser", "Ephesians", "Eph", "Eph", "Paulus", "Paul", 6),
    (50, "NT", "Philippians", "Philipper", "Philippians", "Phil", "Phil", "Paulus", "Paul", 4),
    (51, "NT", "Colossians", "Kolosser", "Colossians", "Kol", "Col", "Paulus", "Paul", 4),
    (52, "NT", "1Thessalonians", "1. Thessalonicher", "1 Thessalonians", "1Thess", "1Thess", "Paulus", "Paul", 5),
    (53, "NT", "2Thessalonians", "2. Thessalonicher", "2 Thessalonians", "2Thess", "2Thess", "Paulus", "Paul", 3),
    (54, "NT", "1Timothy", "1. Timotheus", "1 Timothy", "1Tim", "1Tim", "Paulus", "Paul", 6),
    (55, "NT", "2Timothy", "2. Timotheus", "2 Timothy", "2Tim", "2Tim", "Paulus", "Paul", 4),
    (56, "NT", "Titus", "Titus", "Titus", "Tit", "Titus", "Paulus", "Paul", 3),
    (57, "NT", "Philemon", "Philemon", "Philemon", "Phlm", "Phlm", "Paulus", "Paul", 1),
    (58, "NT", "Hebrews", "Hebräer", "Hebrews", "Hebr", "Heb", "unbekannt", "unknown", 13),
    (59, "NT", "James", "Jakobus", "James", "Jak", "Jas", "Jakobus", "James", 5),
    (60, "NT", "1Peter", "1. Petrus", "1 Peter", "1Petr", "1Pet", "Petrus", "Peter", 5),
    (61, "NT", "2Peter", "2. Petrus", "2 Peter", "2Petr", "2Pet", "Petrus", "Peter", 3),
    (62, "NT", "1John", "1. Johannes", "1 John", "1Joh", "1John", "unbekannt (trad. Johannes)", "unknown (trad. John)", 5),
    (63, "NT", "2John", "2. Johannes", "2 John", "2Joh", "2John", "„der Älteste“ (trad. Johannes)", "'the elder' (trad. John)", 1),
    (64, "NT", "3John", "3. Johannes", "3 John", "3Joh", "3John", "„der Älteste“ (trad. Johannes)", "'the elder' (trad. John)", 1),
    (65, "NT", "Jude", "Judas", "Jude", "Jud", "Jude", "Judas", "Jude", 1),
    (66, "NT", "Revelation", "Offenbarung", "Revelation", "Offb", "Rev", "Johannes", "John", 22),
]

BOOKS = [Book(*r) for r in _RAW]
BY_NR = {b.nr: b for b in BOOKS}


def norm(s: str) -> str:
    """Kleinbuchstaben, nur Buchstaben/Ziffern, Umlaute vereinheitlicht."""
    s = s.lower().replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")
    return "".join(ch for ch in s if ch.isalnum())


_ALIASES: dict[str, Book] = {}
for _b in BOOKS:
    for _n in (_b.slug, _b.name_de, _b.name_en, _b.abbr_de, _b.abbr_en):
        _ALIASES[norm(_n)] = _b

# bibleserver-Schreibweisen und gängige Abkürzungen
_EXTRA = {
    "1mose": 1, "2mose": 2, "3mose": 3, "4mose": 4, "5mose": 5,
    "1mos": 1, "2mos": 2, "3mos": 3, "4mos": 4, "5mos": 5,
    "ex": 2, "dtn": 5, "psalm": 19, "hohelied": 22, "esther": 17, "ruth": 8,
    "zephanja": 36, "klgl": 25, "koh": 21, "hiob": 18, "ijob": 18,
    "mk": 41, "lk": 42, "apostelgeschichte": 44, "offenb": 66, "offenbarung": 66,
    "1kon": 11, "2kon": 12, "1konige": 11, "2konige": 12,
    "1sam": 9, "2sam": 10, "phm": 57, "hebr": 58, "jud": 65, "judas": 65,
}
for _k, _v in _EXTRA.items():
    _ALIASES[_k] = BY_NR[_v]


def find_book(name: str) -> Book | None:
    return _ALIASES.get(norm(name))


def select_books(spec: str | None) -> list[Book]:
    """'all' | 'AT' | 'NT' | kommagetrennte Liste (Namen, Abkürzungen oder Nummern)."""
    if not spec or spec.strip().lower() in ("all", "alle", "*"):
        return list(BOOKS)
    out: list[Book] = []
    for part in spec.split(","):
        p = part.strip()
        if not p:
            continue
        if p.upper() in ("AT", "OT"):
            out += [b for b in BOOKS if b.testament == "AT"]
        elif p.upper() == "NT":
            out += [b for b in BOOKS if b.testament == "NT"]
        elif p.isdigit():
            out.append(BY_NR[int(p)])
        else:
            b = find_book(p)
            if not b:
                raise SystemExit(f"Unknown book: {p!r}")
            out.append(b)
    seen, res = set(), []
    for b in out:
        if b.nr not in seen:
            seen.add(b.nr)
            res.append(b)
    return sorted(res, key=lambda b: b.nr)
