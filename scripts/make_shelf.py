"""Build the Dekk shelf: openly licensed decks in Dekk's own card format.

Usage:
    python3 -I scripts/make_shelf.py <salem_dir> <out_dir>

<salem_dir> holds one folder per Salem deck (B2_1, B2_2, FS), each with the unzipped
`collection.anki2` from https://github.com/salemsajjad/german-anki-decks/tree/main/decks.
Pass "-" to leave the Salem decks as they are and rebuild only Roots First, which comes
from SampleData/German/roots-first-full.csv (already in the repo).

Dekk's own corrections to Roots First live in scripts/shelf-data/german-fixes.tsv (id, field,
value) and are applied here, so a rebuild never loses them. Fields: display, pos, meaning,
plural ("–" for a noun with no plural), ipa, de and en (the example and its English), and
drop (the value says why the card is left out). Levels in REVIEWED have been read card by
card: they also get British spellings and no made-up plurals for uncountable nouns.

Writes <out_dir>/decks/<id>/<version>.json and adds or replaces its decks in <out_dir>/catalogue.json,
leaving the other decks alone. A deck whose contents changed gets the next `version`, which
is how the app knows to refresh a copy someone already added. The app bundles the catalogue
and the starter deck; the other decks download on demand from the public
sokratus/dekk-shelf repo (GitHub Pages). Publish the whole <out_dir> there, then keep only
catalogue.json and the starter deck in the app's Shelf/ folder.

Salem's A1.1 to B1.2 decks are left out on purpose: they follow the Goethe-Institut exam word
lists, whose selection Salem's CC BY-SA licence can't clear. Beginner levels come from Roots
First (frequency-ranked, built from Wiktionary and wordfreq data).
"""
import csv, hashlib, html, json, os, re, sqlite3, sys

salem_dir, out = sys.argv[1:3]
here = os.path.dirname(os.path.abspath(__file__))
roots_csv = os.path.join(here, "..", "SampleData", "German", "roots-first-full.csv")
fixes_tsv = os.path.join(here, "shelf-data", "german-fixes.tsv")

# Levels read card by card against the card standard (see german-fixes.tsv).
REVIEWED = {"A1", "A2", "B1", "B2"}
NO_PLURAL = "–"  # Card.noPlural in the app

FIXES = {}
with open(fixes_tsv, encoding="utf-8") as fh:
    for row in csv.DictReader(fh, delimiter="\t"):
        FIXES.setdefault(row["id"], {})[row["field"]] = row["value"]

# The source is in American English; Dekk's cards are in British English.
BRITISH = {
    "color": "colour", "colors": "colours", "colorful": "colourful", "favorite": "favourite", "center": "centre",
    "centers": "centres", "liter": "litre", "liters": "litres", "meter": "metre", "meters": "metres",
    "kilometer": "kilometre", "kilometers": "kilometres", "centimeter": "centimetre", "centimeters": "centimetres",
    "theater": "theatre", "theaters": "theatres", "neighbor": "neighbour", "neighbors": "neighbours",
    "neighborhood": "neighbourhood", "behavior": "behaviour", "fulfill": "fulfil", "traveling": "travelling",
    "traveled": "travelled", "traveler": "traveller", "gray": "grey", "soccer": "football", "apartment": "flat",
    "apartments": "flats", "movie": "film", "movies": "films", "vacation": "holiday", "cell phone": "mobile phone",
    "cellphone": "mobile phone", "pants": "trousers", "math": "maths", "on the weekend": "at the weekend",
    "on weekends": "at weekends", "subway": "underground", "realize": "realise", "realized": "realised",
    "realizes": "realises", "organize": "organise", "organized": "organised", "organizes": "organises",
    "organization": "organisation", "organizations": "organisations", "recognize": "recognise",
    "recognized": "recognised", "apologize": "apologise", "apologized": "apologised", "honor": "honour",
    "labor": "labour", "favor": "favour", "humor": "humour", "rumor": "rumour", "harbor": "harbour",
    "jewelry": "jewellery", "mom": "mum", "airplane": "aeroplane", "airplanes": "aeroplanes", "defense": "defence",
    "analyze": "analyse", "analyzed": "analysed", "elevator": "lift", "sidewalk": "pavement", "garbage": "rubbish",
    "trash": "rubbish", "gas station": "petrol station", "program": "programme", "programs": "programmes",
    "canceled": "cancelled", "criticize": "criticise", "criticized": "criticised", "emphasize": "emphasise",
    "summarize": "summarise", "specialized": "specialised", "practicing": "practising", "skeptical": "sceptical",
    "check": "check", "judgment": "judgement", "aluminum": "aluminium", "downtown": "town centre",
    "grocery store": "supermarket", "drugstore": "chemist's", "pharmacy": "pharmacy", "cookie": "biscuit",
    "cookies": "biscuits", "candy": "sweets", "soccer ball": "football", "truck": "lorry", "trucks": "lorries",
    "railroad": "railway", "fall semester": "autumn term", "licence plate": "number plate",
    "license plate": "number plate", "driver's license": "driving licence", "takeoff": "take-off", "cozy": "cosy", "catalog": "catalogue", "tire": "tyre", "tires": "tyres",
    "mommy": "mummy", "plow": "plough", "theater director": "theatre director", "labor union": "trade union",
    "kilogram": "kilogram", "cafe": "café", "favorites": "favourites", "neighboring": "neighbouring",
    "honest": "honest", "counselor": "counsellor", "jewelery": "jewellery", "math": "maths",
}
BRITISH_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, BRITISH), key=len, reverse=True)) + r")\b", re.I)


def british(s):
    def swap(m):
        word = BRITISH[m.group(0).lower()]
        return word.capitalize() if m.group(0)[0].isupper() else word
    return BRITISH_RE.sub(swap, s or "")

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


def roots_plural(note):
    """The plural out of a note like "pl. die Präsidenten · gen. des Präsidenten · N-Dekl."."""
    for part in note.split(" · "):
        if part.strip().startswith("pl. "):
            return part.strip().removeprefix("pl. ").strip()
    return None


def roots_card(r):
    fix = FIXES.get(r["id"], {})
    if "drop" in fix:
        return None
    reviewed = r["level"] in REVIEWED
    pos = fix.get("pos", r["partOfSpeech"])
    display = fix.get("display", r["display"]).strip()
    article = None
    front = display
    if pos.startswith("NOUN"):
        head, _, rest = display.partition(" ")
        if head in ("der", "die", "das") and rest:
            front = rest
            article = Card_plural_only if pos == "NOUN · PLURAL" else head
    grammar_note = r["grammar"].strip()
    plural = fix.get("plural") or roots_plural(grammar_note)
    if reviewed and not plural and "uncountable" in grammar_note:
        plural = NO_PLURAL
    if article == Card_plural_only:
        plural = None
    grammar = ROOTS_POS.get(pos, pos.title())
    meaning = fix.get("meaning", r["meaning"]).strip()
    example = fix.get("de") or unmark(r["exampleDE"])
    english = fix.get("en", r["exampleEN"]).strip() or None
    if reviewed:
        meaning, english = british(meaning), british(english) or None
    return card(r["id"], front, meaning, article, grammar, plural, fix.get("ipa", r["ipa"]),
                example, english, f"roots {r['level'].lower()}")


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
    id = f"{prefix}-{nid}"
    fix = FIXES.get(id, {})
    if "drop" in fix:
        return None
    word = plain(f["Word"])
    g = (f.get("Gender") or "").strip()
    if not g:
        m = re.search(r'class="(m|f|n|pl)"', f["Word"])
        g = m.group(1) if m else ""
    plural = plain(f["Plural"]).removeprefix("Pl.").strip() or None
    # "der Lehrer / die Lehrerin": the card asks one word, so it keeps the first form.
    if g in ARTICLE and " / " in word:
        word = word.split(" / ")[0]
        plural = plural.split(" / ")[0] if plural else None
    word = re.sub(r"\s*\([^)]*\)$", "", word)  # "die Straßenverkehrsordnung (StVO)"
    separable = "·" in word
    word = word.replace("·", "")  # "um·schreiben"
    article = None
    front = word
    if g in ARTICLE and word.startswith(ARTICLE[g] + " "):
        article, front = ARTICLE[g], word[len(ARTICLE[g]) + 1:]
        if " " in front:  # "der grüne Pfeil" is a phrase: shown whole, with no der/die/das question
            article, front = None, word
    elif g == "pl" and word.startswith("die "):
        article, front = Card_plural_only, word[4:]
    front = fix.get("display", front)
    pos = plain(f["POS"])
    grammar = f"{pos}, {GENDER_WORD[g]}" if pos == "Nomen" and g in GENDER_WORD else pos
    if separable and pos == "Verb":
        grammar = "Verb, trennbar"
    extra = plain(f["Grammar"])
    if extra:
        grammar = f"{grammar} · {extra}" if grammar else extra
    if plural and "ohne Plural" in plural:
        plural = NO_PLURAL
    elif plural and "nur Plural" in plural:
        plural = None
    plural = fix.get("plural", plural)
    example = fix.get("de") or plain(re.sub(r"</?b>", "", f["Example"] or "")) or None
    english = fix.get("en") or plain(f["ExampleEN"]) or None
    meaning = fix.get("meaning") or plain(f["Meaning"])
    return card(id, front, meaning, article, grammar or None, plural, fix.get("ipa", f["IPA"]), example, english)


# ---------------- The shelf ----------------

ROOTS = {"name": "Roots First", "author": "Blake Caldwell", "licence": "CC BY-SA 4.0",
         "url": "https://github.com/wblakecaldwell/anki-german-roots-first"}
SALEM = {"name": "German Vocabulary Anki Decks", "author": "Sajjad Salem", "licence": "CC BY-SA 4.0",
         "url": "https://github.com/salemsajjad/german-anki-decks"}

decks = []
for level, blurb in [("A1", "The first 500 words, most frequent first"), ("A2", "Everyday German, roots before compounds"),
                     ("B1", "Work, news and opinions"), ("B2", "Abstract and formal words")]:
    cards = [c for c in (roots_card(r) for r in roots if r["level"] == level) if c]
    decks.append({"id": f"roots-{level.lower()}", "title": f"German {level}", "subtitle": blurb, "level": level,
                  "source": ROOTS, "cards": cards})
for folder, id, title, level, blurb in [] if salem_dir == "-" else [
    ("B2_1", "salem-b2-1", "German B2 · Part 1", "B2", "With verb tables and examples"),
    ("B2_2", "salem-b2-2", "German B2 · Part 2", "B2", "With verb tables and examples"),
    ("FS", "salem-driving", "German for the driving test", None, "Road signs, rules and the car"),
]:
    cards = [c for c in (salem_card(id, nid, f) for nid, f in salem_notes(folder)) if c]
    decks.append({"id": id, "title": title, "subtitle": blurb, "level": level, "source": SALEM, "cards": cards})

STARTER = "roots-a1"
os.makedirs(os.path.join(out, "decks"), exist_ok=True)
cat_path = os.path.join(out, "catalogue.json")
catalogue = {"format": FORMAT, "decks": []}
if os.path.exists(cat_path):
    with open(cat_path, encoding="utf-8") as fh:
        catalogue = json.load(fh)
known = {e["id"]: e for e in catalogue["decks"]}
for d in decks:
    body = json.dumps({"format": FORMAT, "id": d["id"], "title": d["title"], "language": "de", "cards": d["cards"]},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # Peek: three nouns, one of each gender where the deck has them.
    peek = []
    for art in ("die", "das", "der"):
        hit = next((c for c in d["cards"] if c.get("article") == art and len(c["front"]) <= 9), None)
        if hit: peek.append({"front": hit["front"], "back": hit["back"], "article": art})
    sha = hashlib.sha256(body).hexdigest()
    entry = known.get(d["id"])
    if entry is None:
        entry = known[d["id"]] = {"id": d["id"], "version": 0, "sha256": None}
        catalogue["decks"].append(entry)
    changed = entry["sha256"] != sha
    # Keys other builders add to an entry (its topic) stay as they are.
    entry.update({"title": d["title"], "subtitle": d["subtitle"], "language": "de", "level": d["level"],
                  "cardCount": len(d["cards"]), "bytes": len(body), "sha256": sha,
                  "version": entry["version"] + 1 if changed else entry["version"],
                  "source": d["source"], "peek": peek, "starter": d["id"] == STARTER})
    # Each version gets a file of its own, never rewritten: shipped apps check the bytes
    # against the catalogue they carry. decks/<id>.json stays as it is for older apps.
    os.makedirs(os.path.join(out, "decks", d["id"]), exist_ok=True)
    with open(os.path.join(out, "decks", d["id"], f"{entry['version']}.json"), "wb") as fh:
        fh.write(body)
    print(f"{d['id']:15} {len(d['cards']):5} cards {len(body) / 1024:7.0f} KB  v{entry['version']}{'  changed' if changed else ''}")
with open(cat_path, "w", encoding="utf-8") as fh:
    json.dump(catalogue, fh, ensure_ascii=False, indent=1)
