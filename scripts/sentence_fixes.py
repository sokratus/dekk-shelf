"""Dekk's corrections to the Tatoeba sentence decks.

make_sentences.py applies them as it builds. To apply them to a shelf that is already built,
without the Tatoeba exports:

    python3 -I scripts/sentence_fixes.py <shelf_dir>

That writes <shelf_dir>/decks/sentences-*/<version>.json and credits, and gives a changed deck the
next `version` in catalogue.json, which is how the app knows to refresh a copy someone added.

Two kinds of correction:
  * Spelling from before the 1996 reform (daß, muß, wußte) becomes today's, in every sentence.
  * scripts/shelf-data/sentence-fixes.tsv (id, field, value) for sentences read one by one:
    `drop` leaves a sentence out (the value says why), `front` and `back` replace the German
    or the English. A dropped sentence is not replaced, so nothing unread slips in.

Tatoeba's licence (CC BY 2.0 FR) allows changes when they are marked: credits/<deck>.tsv
says "edited" for every sentence whose text differs from the original.
"""
import csv
import hashlib
import json
import os
import re
import sys

OLD_SPELLING = {
    "daß": "dass", "muß": "muss", "mußt": "musst", "mußte": "musste", "mußten": "mussten", "mußtest": "musstest",
    "müßte": "müsste", "müßten": "müssten", "müßt": "müsst", "wußte": "wusste", "wußten": "wussten",
    "wußtest": "wusstest", "gewußt": "gewusst", "wüßte": "wüsste", "bewußt": "bewusst", "unbewußt": "unbewusst",
    "laß": "lass", "laßt": "lasst", "läßt": "lässt", "ißt": "isst", "eßt": "esst", "paßt": "passt",
    "gepaßt": "gepasst", "paß": "pass", "faßt": "fasst", "haßt": "hasst", "haß": "hass", "küßt": "küsst",
    "kuß": "kuss", "fluß": "fluss", "schluß": "schluss", "schloß": "schloss", "bißchen": "bisschen",
    "biß": "biss", "iß": "iss", "gewiß": "gewiss", "häßlich": "hässlich", "wißt": "wisst", "mißt": "misst", "naß": "nass",
    "riß": "riss", "schoß": "schoss", "vergiß": "vergiss", "vergißt": "vergisst", "vergeßt": "vergesst",
    "eßbar": "essbar", "rußland": "russland", "paßte": "passte", "mußt's": "musst's", "anschluß": "anschluss",
    "entschluß": "entschluss", "abschluß": "abschluss", "einfluß": "einfluss", "genuß": "genuss", "nuß": "nuss",
    "prozeß": "prozess", "streß": "stress", "kongreß": "kongress", "fitneß": "fitness", "boß": "boss",
}
WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+")
FIXES = {}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "shelf-data", "sentence-fixes.tsv"),
          encoding="utf-8") as fh:
    for row in csv.DictReader(fh, delimiter="\t"):
        FIXES.setdefault(row["id"], {})[row["field"]] = row["value"]


def modern(text):
    def swap(m):
        new = OLD_SPELLING.get(m.group(0).lower())
        if not new:
            return m.group(0)
        return new.capitalize() if m.group(0)[0].isupper() else new
    return WORD.sub(swap, text)


def polish(cards):
    """The cards to ship, and the ids of those whose text is no longer the contributor's own."""
    kept, edited = [], set()
    for card in cards:
        fix = FIXES.get(card["id"], {})
        if "drop" in fix:
            continue
        front = fix.get("front") or modern(card["front"])
        back = fix.get("back") or card["back"]
        if (front, back) != (card["front"], card["back"]):
            edited.add(card["id"])
        kept.append({**card, "front": front, "back": back})
    return kept, edited


def body_of(deck_id, title, cards, format=1):
    return json.dumps({"format": format, "id": deck_id, "title": title, "language": "de", "cards": cards},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def next_version(entry, sha):
    """The catalogue version for a deck with this checksum: one more when its contents changed."""
    if entry is None:
        return 1
    return entry["version"] + 1 if entry["sha256"] != sha else entry["version"]


if __name__ == "__main__":
    shelf = sys.argv[1]
    cat_path = os.path.join(shelf, "catalogue.json")
    with open(cat_path, encoding="utf-8") as fh:
        catalogue = json.load(fh)
    for entry in catalogue["decks"]:
        if not entry["id"].startswith("sentences-"):
            continue
        path = os.path.join(shelf, "decks", entry["id"], f"{entry['version']}.json")
        with open(path, encoding="utf-8") as fh:
            deck = json.load(fh)
        cards, edited = polish(deck["cards"])
        body = body_of(deck["id"], deck["title"], cards, deck["format"])
        sha = hashlib.sha256(body).hexdigest()
        credits = os.path.join(shelf, "credits", f"{entry['id']}.tsv")
        with open(credits, encoding="utf-8") as fh:
            rows = [line.rstrip("\n").split("\t") for line in fh]
        keep = {c["id"].removeprefix("tatoeba-") for c in cards}
        with open(credits, "w", encoding="utf-8") as fh:
            fh.write("\t".join(rows[0][:4] + ["changes"]) + "\n")
            for row in rows[1:]:
                if row[0] in keep:
                    was = row[4] if len(row) > 4 else ""
                    fh.write("\t".join(row[:4] + ["edited" if f"tatoeba-{row[0]}" in edited else was]) + "\n")
        was_count = entry["cardCount"]
        entry.update({"cardCount": len(cards), "bytes": len(body), "version": next_version(entry, sha), "sha256": sha})
        # A changed deck is a new version, in a file of its own; the old one stays (see README).
        with open(os.path.join(shelf, "decks", entry["id"], f"{entry['version']}.json"), "wb") as fh:
            fh.write(body)
        fronts = {c["front"] for c in cards}
        if not any(p["front"] in fronts for p in entry.get("peek", [])):
            fits = [c for c in cards[:50] if len(c["front"]) <= 28]
            short = max(fits, key=lambda c: len(c["front"])) if fits else cards[0]
            entry["peek"] = [{"front": short["front"], "back": short["back"]}]
        print(f"{entry['id']:15} {was_count} -> {len(cards)} cards, {len(edited)} edited, v{entry['version']}")
    with open(cat_path, "w", encoding="utf-8") as fh:
        json.dump(catalogue, fh, ensure_ascii=False, indent=1)
