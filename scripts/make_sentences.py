"""Build the "German in sentences" shelf decks from open data.

    python3 -I scripts/make_sentences.py <tatoeba_dir> <shelf_dir>

<tatoeba_dir> holds three Tatoeba exports, unpacked
(https://downloads.tatoeba.org/exports/per_language/):
    deu_sentences_detailed.tsv, eng_sentences_detailed.tsv, deu-eng_links.tsv

Sentences come from Tatoeba (CC BY 2.0 FR). Tatoeba's CC0 export has almost no German, so
these decks use the main export and credit every sentence's author in
<shelf_dir>/credits/<deck>.tsv. Difficulty comes from wordfreq (CC BY-SA 4.0, built from
SUBTLEX, OpenSubtitles, Google Books Ngrams and others): a sentence is as hard as its rarest
word. Needs `pip install wordfreq`.

Writes <shelf_dir>/decks/<id>.json and credits/<id>.tsv, and adds or replaces the decks in
<shelf_dir>/catalogue.json, leaving the other decks alone.
"""
import hashlib
import json
import os
import re
import sys

from wordfreq import zipf_frequency

FORMAT = 1
src, out = sys.argv[1], sys.argv[2]

# Tatoeba's stock characters and the odd name read as noise on a flashcard.
NAMES = {"tom", "mary", "maria", "john", "jim", "ken", "mike", "tony", "layla", "sami", "dan", "linda",
         "fadil", "yanni", "skura", "emily", "jack", "bob", "alice", "jane", "lucy", "taro", "tomás", "tomas"}
WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+(?:-[A-Za-zÄÖÜäöüß]+)*")
CLEAN = re.compile(r"^[A-ZÄÖÜ][^\"„“”«»()\[\]{}<>/\\@#*_~|0-9]*[.!?]$")


def read(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 4:
                yield parts[0], parts[2], parts[3]


deu = {i: (text, user) for i, text, user in read(os.path.join(src, "deu_sentences_detailed.tsv"))}
eng = {i: (text, user) for i, text, user in read(os.path.join(src, "eng_sentences_detailed.tsv"))}
links = {}
with open(os.path.join(src, "deu-eng_links.tsv"), encoding="utf-8") as fh:
    for line in fh:
        a, b = line.split()
        if a in deu and b in eng:
            links.setdefault(a, []).append(b)


def words(text):
    return WORD.findall(text)


def usable(text, user):
    return (user not in ("", r"\N") and CLEAN.match(text) and "  " not in text
            and not any(w.lower() in NAMES for w in words(text)))


seen = set()
candidates = []
for i, (text, user) in deu.items():
    if i not in links or not usable(text, user):
        continue
    key = re.sub(r"\W+", " ", text.lower()).strip()
    if key in seen:
        continue
    english = [e for e in sorted(links[i], key=int) if usable(*eng[e])]
    if not english:
        continue
    ws = words(text)
    if not ws:
        continue
    zipfs = [zipf_frequency(w, "de") for w in ws]
    seen.add(key)
    candidates.append({"id": i, "text": text, "user": user, "eng": english[0], "n": len(ws),
                       "min": min(zipfs), "mean": sum(zipfs) / len(zipfs)})

LEVELS = [
    # id, title, level, subtitle, words, rarest word's zipf
    ("sentences-a1", "German in sentences · A1", "A1", "Short everyday sentences, easiest first", (3, 7), 5.0),
    ("sentences-a2", "German in sentences · A2", "A2", "Plans, places and the past", (4, 9), 4.4),
    ("sentences-b1", "German in sentences · B1", "B1", "Opinions, reasons and longer thoughts", (5, 12), 3.8),
]
PER_DECK = 500
SOURCE = {"name": "Tatoeba", "author": "Tatoeba contributors", "licence": "CC BY 2.0 FR", "url": "https://tatoeba.org"}

taken = set()
decks = []
for deck_id, title, level, subtitle, (lo, hi), floor in LEVELS:
    pool = [c for c in candidates if c["id"] not in taken and lo <= c["n"] <= hi and c["min"] >= floor]
    # A stable spread across the whole collection, then no more than two sentences that open the same way.
    pool.sort(key=lambda c: hashlib.sha256(c["id"].encode()).hexdigest())
    openings, chosen = {}, []
    for c in pool:
        opening = " ".join(words(c["text"])[:3]).lower()
        if openings.get(opening, 0) >= 2:
            continue
        openings[opening] = openings.get(opening, 0) + 1
        chosen.append(c)
        if len(chosen) == PER_DECK:
            break
    taken.update(c["id"] for c in chosen)
    chosen.sort(key=lambda c: (-round(c["mean"], 1), c["n"], int(c["id"])))
    cards = [{"id": f"tatoeba-{c['id']}", "front": c["text"], "back": eng[c["eng"]][0], "tags": "tatoeba"}
             for c in chosen]
    decks.append((deck_id, title, level, subtitle, chosen, cards))

os.makedirs(os.path.join(out, "decks"), exist_ok=True)
os.makedirs(os.path.join(out, "credits"), exist_ok=True)
cat_path = os.path.join(out, "catalogue.json")
with open(cat_path, encoding="utf-8") as fh:
    catalogue = json.load(fh)
ours = {d[0] for d in decks}
entries = [e for e in catalogue["decks"] if e["id"] not in ours]
for deck_id, title, level, subtitle, chosen, cards in decks:
    body = json.dumps({"format": FORMAT, "id": deck_id, "title": title, "language": "de", "cards": cards},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with open(os.path.join(out, "decks", f"{deck_id}.json"), "wb") as fh:
        fh.write(body)
    with open(os.path.join(out, "credits", f"{deck_id}.tsv"), "w", encoding="utf-8") as fh:
        fh.write("german_id\tgerman_author\tenglish_id\tenglish_author\n")
        for c in chosen:
            fh.write(f"{c['id']}\t{c['user']}\t{c['eng']}\t{eng[c['eng']][1]}\n")
    # Peek: one short sentence, shown across the whole band.
    fits = [c for c in cards[:50] if len(c["front"]) <= 28]
    short = max(fits, key=lambda c: len(c["front"])) if fits else cards[0]
    entries.append({"id": deck_id, "title": title, "subtitle": subtitle, "language": "de", "level": level,
                    "cardCount": len(cards), "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                    "version": 1, "source": SOURCE, "peek": [{"front": short["front"], "back": short["back"]}],
                    "starter": False})
    print(f"{deck_id:15} {len(cards):5} cards {len(body) / 1024:7.0f} KB   e.g. {cards[0]['front']} / {cards[-1]['front']}")

catalogue["decks"] = entries
with open(cat_path, "w", encoding="utf-8") as fh:
    json.dump(catalogue, fh, ensure_ascii=False, indent=1)
