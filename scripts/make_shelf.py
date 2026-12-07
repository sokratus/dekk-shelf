"""Build the Dekk shelf: openly licensed decks in Dekk's own card format.

Usage:
    python3 -I scripts/make_shelf.py <salem_dir> <out_dir>

<salem_dir> holds one folder per Salem deck (B2_1, B2_2, FS), each with the unzipped
`collection.anki2` from https://github.com/salemsajjad/german-anki-decks/tree/main/decks.
Roots First comes from SampleData/German/roots-first-full.csv (already in the repo).

Writes <out_dir>/catalogue.json and <out_dir>/decks/<id>.json. The app bundles the catalogue
and the starter deck; the other decks download on demand.

Salem's A1.1 to B1.2 decks are left out on purpose: they follow the Goethe-Institut exam word
lists, whose selection Salem's CC BY-SA licence can't clear. Beginner levels come from Roots
First (frequency-ranked, built from Wiktionary and wordfreq data).
"""
import csv, hashlib, html, json, os, re, sqlite3, sys

salem_dir, out = sys.argv[1:3]
here = os.path.dirname(os.path.abspath(__file__))
roots_csv = os.path.join(here, "..", "SampleData", "German", "roots-first-full.csv")

TAG = re.compile(r"<[^>]+>")
ARTICLE = {"m": "der", "f": "die", "n": "das"}
GENDER_WORD = {"m": "maskulin", "f": "feminin", "n": "neutral"}
FORMAT = 1


def plain(s):
    s = re.sub(r"<br\s*/?>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(TAG.sub("", s))).strip()


def unmark(s):
    """Example sentences mark the word with **…**; Dekk shows them as plain text."""
    return (s or "").replace("**", "").strip() or None


def ipa(s):
    s = (s or "").strip()
    return s.strip("/[]").strip() or None


def card(id, front, back, article=None, grammar=None, plural=None, pron=None, example=None, translation=None, tags=None):
    c = {"id": id, "front": front, "back": back, "article": article, "grammar": grammar, "plural": plural,
         "ipa": ipa(pron), "example": example, "translation": translation, "tags": tags}
    return {k: v for k, v in c.items() if v}


# ---------------- Roots First (Blake Caldwell, CC BY-SA 4.0) ----------------

ROOTS_POS = {
    "NOUN · MASC": "Nomen, maskulin", "NOUN · FEM": "Nomen, feminin", "NOUN · NEUT": "Nomen, neutral",
    "NOUN · PLURAL": "Nomen, Plural", "VERB": "Verb", "VERB · SEP": "Verb, trennbar", "ADJ": "Adjektiv",
    "ADV": "Adverb", "PREP": "Präposition", "PREP+ART": "Präposition", "CONJ": "Konjunktion", "PRON": "Pronomen",
    "NUM": "Zahl", "INTERJ": "Ausruf", "DET": "Artikel", "ARTICLE": "Artikel", "PARTICLE": "Partikel",
}


def roots_card(r):
    pos = r["partOfSpeech"]
    display = r["display"].strip()
    article = None
    front = display
    if pos.startswith("NOUN"):
        head, _, rest = display.partition(" ")
        if head in ("der", "die", "das") and rest:
            front = rest
            article = Card_plural_only if pos == "NOUN · PLURAL" else head
    grammar_note = r["grammar"].strip()
    plural = None
    if grammar_note.startswith("pl. "):
        plural = grammar_note.removeprefix("pl. ")
    grammar = ROOTS_POS.get(pos, pos.title())
    return card(r["id"], front, r["meaning"].strip(), article, grammar, plural, r["ipa"],
                unmark(r["exampleDE"]), r["exampleEN"].strip() or None, f"roots {r['level'].lower()}")


Card_plural_only = "die (pl.)"  # Card.pluralOnlyArticle in the app

roots = sorted(csv.DictReader(open(roots_csv, encoding="utf-8")), key=lambda r: int(r["frequencyRank"] or 99999))


# ---------------- Salem (Sajjad Salem, CC BY-SA 4.0) ----------------

def salem_notes(folder):
    con = sqlite3.connect(os.path.join(salem_dir, folder, "collection.anki2"))
    model = list(json.loads(con.execute("select models from col").fetchone()[0]).values())[0]
    names = [f["name"] for f in model["flds"]]
    for nid, flds, tags in con.execute("select id, flds, tags from notes order by id"):
        yield nid, dict(zip(names, flds.split("\x1f")))


def salem_card(prefix, nid, f):
    word = plain(f["Word"])
    g = (f.get("Gender") or "").strip()
    if not g:
        m = re.search(r'class="(m|f|n|pl)"', f["Word"])
        g = m.group(1) if m else ""
    article = None
    front = word
    if g in ARTICLE and word.startswith(ARTICLE[g] + " "):
        article, front = ARTICLE[g], word[len(ARTICLE[g]) + 1:]
    elif g == "pl" and word.startswith("die "):
        article, front = Card_plural_only, word[4:]
    pos = plain(f["POS"])
    grammar = f"{pos}, {GENDER_WORD[g]}" if pos == "Nomen" and g in GENDER_WORD else pos
    extra = plain(f["Grammar"])
    if extra:
        grammar = f"{grammar} · {extra}" if grammar else extra
    plural = plain(f["Plural"]).removeprefix("Pl.").strip() or None
    example = plain(re.sub(r"</?b>", "", f["Example"] or "")) or None
    return card(f"{prefix}-{nid}", front, plain(f["Meaning"]), article, grammar or None, plural, f["IPA"],
                example, plain(f["ExampleEN"]) or None)


# ---------------- The shelf ----------------

ROOTS = {"name": "Roots First", "author": "Blake Caldwell", "licence": "CC BY-SA 4.0",
         "url": "https://github.com/wblakecaldwell/anki-german-roots-first"}
SALEM = {"name": "German Vocabulary Anki Decks", "author": "Sajjad Salem", "licence": "CC BY-SA 4.0",
         "url": "https://github.com/salemsajjad/german-anki-decks"}

decks = []
for level, blurb in [("A1", "The first 500 words, most frequent first"), ("A2", "Everyday German, roots before compounds"),
                     ("B1", "Work, news and opinions"), ("B2", "Abstract and formal words")]:
    cards = [roots_card(r) for r in roots if r["level"] == level]
    decks.append({"id": f"roots-{level.lower()}", "title": f"German {level}", "subtitle": blurb, "level": level,
                  "source": ROOTS, "cards": cards})
for folder, id, title, level, blurb in [
    ("B2_1", "salem-b2-1", "German B2 · Part 1", "B2", "With verb tables and examples"),
    ("B2_2", "salem-b2-2", "German B2 · Part 2", "B2", "With verb tables and examples"),
    ("FS", "salem-driving", "German for the driving test", None, "Road signs, rules and the car"),
]:
    cards = [salem_card(id, nid, f) for nid, f in salem_notes(folder)]
    decks.append({"id": id, "title": title, "subtitle": blurb, "level": level, "source": SALEM, "cards": cards})

STARTER = "roots-a1"
os.makedirs(os.path.join(out, "decks"), exist_ok=True)
entries = []
for d in decks:
    body = json.dumps({"format": FORMAT, "id": d["id"], "title": d["title"], "language": "de", "cards": d["cards"]},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with open(os.path.join(out, "decks", f"{d['id']}.json"), "wb") as fh:
        fh.write(body)
    # Peek: three nouns, one of each gender where the deck has them.
    peek = []
    for art in ("die", "das", "der"):
        hit = next((c for c in d["cards"] if c.get("article") == art and len(c["front"]) <= 9), None)
        if hit: peek.append({"front": hit["front"], "back": hit["back"], "article": art})
    entries.append({"id": d["id"], "title": d["title"], "subtitle": d["subtitle"], "language": "de", "level": d["level"],
                    "cardCount": len(d["cards"]), "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                    "version": 1, "source": d["source"], "peek": peek, "starter": d["id"] == STARTER})
with open(os.path.join(out, "catalogue.json"), "w", encoding="utf-8") as fh:
    json.dump({"format": FORMAT, "decks": entries}, fh, ensure_ascii=False, indent=1)
for e in entries:
    print(f"{e['id']:15} {e['cardCount']:5} cards {e['bytes'] / 1024:7.0f} KB")
