"""Checks the shelf before it's published. Fails if any deck wouldn't download and import in
Dekk, or if a published file changed.

    python3 -I scripts/check_shelf.py [<shelf_dir>] [--base <git rev>]

- Every catalogue entry has decks/<id>/<version>.json, its bytes match the entry's sha256,
  and it reads as the app's deck file (format, id, title, language, cards with id, front and
  back; optional fields are strings; media entries have name, bytes and sha256). Every
  picture it lists is in media/ with a matching checksum.
- With --base: no file under decks/ or media/ that exists at <base> was changed or removed.
  Shipped apps check downloads against the catalogue they carry, so a published file is
  never rewritten: a corrected deck is a new version, in a new file.
"""
import hashlib, json, os, subprocess, sys

args = sys.argv[1:]
base = None
if "--base" in args:
    i = args.index("--base")
    base = args[i + 1]
    del args[i:i + 2]
shelf = args[0] if args else "."
problems = []

def sha(data):
    return hashlib.sha256(data).hexdigest()

def need(cond, message):
    if not cond:
        problems.append(message)
    return cond

OPTIONAL = ("article", "grammar", "plural", "ipa", "example", "translation", "tags",
            # Deck format 2: multiple choice.
            "kind", "options", "prompt", "eyebrow")
MARKER = "\x06"

with open(os.path.join(shelf, "catalogue.json"), encoding="utf-8") as fh:
    catalogue = json.load(fh)
need(isinstance(catalogue.get("format"), int), "catalogue: format must be a number")
ids = set()
for entry in catalogue["decks"]:
    deck_id, version = entry.get("id"), entry.get("version")
    need(deck_id not in ids, f"{deck_id}: listed twice")
    ids.add(deck_id)
    for key, kind in (("id", str), ("title", str), ("subtitle", str), ("language", str), ("cardCount", int),
                      ("bytes", int), ("sha256", str), ("version", int), ("source", dict), ("peek", list), ("starter", bool)):
        need(isinstance(entry.get(key), kind), f"{deck_id}: catalogue entry needs {key} ({kind.__name__})")
    for key, kind in (("level", str), ("topic", str), ("minFormat", int), ("group", str), ("groupTitle", str), ("variant", str), ("groupSubtitle", str)):
        need(entry.get(key) is None or isinstance(entry[key], kind), f"{deck_id}: catalogue entry's {key} must be {kind.__name__}")
    need(all(isinstance(p.get("front"), str) and isinstance(p.get("back"), str) for p in entry.get("peek", [])),
         f"{deck_id}: every peek needs front and back")
    path = os.path.join(shelf, "decks", str(deck_id), f"{version}.json")
    if not need(os.path.exists(path), f"{deck_id}: missing {path}"):
        continue
    with open(path, "rb") as fh:
        body = fh.read()
    if not need(sha(body) == entry.get("sha256"), f"{deck_id} v{version}: checksum doesn't match the catalogue"):
        continue
    try:
        deck = json.loads(body)
    except ValueError as error:
        need(False, f"{deck_id} v{version}: not JSON ({error})")
        continue
    for key, kind in (("format", int), ("id", str), ("title", str), ("language", str), ("cards", list)):
        need(isinstance(deck.get(key), kind), f"{deck_id} v{version}: deck file needs {key} ({kind.__name__})")
    need(deck.get("id") == deck_id, f"{deck_id} v{version}: deck file says id {deck.get('id')}")
    need(len(deck.get("cards", [])) == entry.get("cardCount"), f"{deck_id} v{version}: cardCount doesn't match")
    for n, card in enumerate(deck.get("cards", [])):
        for key in ("id", "front", "back"):
            need(isinstance(card.get(key), str), f"{deck_id} v{version} card {n}: needs {key}")
        for key in OPTIONAL:
            need(card.get(key) is None or isinstance(card[key], str), f"{deck_id} v{version} card {n}: {key} must be text")
        if card.get("kind") == "quiz":
            # A multiple-choice card needs a newer app: the entry must say so, or older apps
            # would show it. Its answer is one of its options.
            need((entry.get("minFormat") or 1) >= 2 and deck.get("format", 1) >= 2,
                 f"{deck_id} v{version}: quiz cards need minFormat and format 2")
            options = (card.get("options") or "").split("|")
            need(len(options) >= 2 and all(o.strip() for o in options), f"{deck_id} v{version} card {n}: quiz needs options")
            need(card.get("back") in options, f"{deck_id} v{version} card {n}: the answer isn't one of the options")
            need(isinstance(card.get("prompt"), str) and card["prompt"].strip(), f"{deck_id} v{version} card {n}: quiz needs a prompt")
        # Every picture a card shows is listed with the deck, so it downloads.
        listed = {m.get("name") for m in deck.get("media") or []}
        for field in ("front", "back", "options"):
            text = card.get(field) or ""
            for name in text.split(MARKER)[1::2]:
                need(name in listed, f"{deck_id} v{version} card {n}: picture {name} isn't in the deck's media")
    for media in deck.get("media") or []:
        name = media.get("name")
        if not (need(isinstance(name, str) and isinstance(media.get("bytes"), int) and isinstance(media.get("sha256"), str),
                     f"{deck_id} v{version}: media entry needs name, bytes and sha256")):
            continue
        picture = os.path.join(shelf, "media", name)
        if need(os.path.exists(picture), f"{deck_id} v{version}: missing media/{name}"):
            with open(picture, "rb") as fh:
                need(sha(fh.read()) == media["sha256"], f"{deck_id} v{version}: media/{name} checksum doesn't match")

# decks/<id>.json is what apps from before versioned files download: it holds version 1 for
# good, byte for byte the same as decks/<id>/1.json.
for deck_id in ids:
    legacy = os.path.join(shelf, "decks", f"{deck_id}.json")
    first = os.path.join(shelf, "decks", deck_id, "1.json")
    if os.path.exists(legacy) and need(os.path.exists(first), f"{deck_id}: decks/{deck_id}/1.json is missing"):
        with open(legacy, "rb") as a, open(first, "rb") as b:
            need(a.read() == b.read(), f"decks/{deck_id}.json must stay version 1 for older apps")

def is_legacy_restored(path):
    """A legacy file put back to version 1 (the one change ever allowed to one)."""
    name = os.path.basename(path)
    if os.path.dirname(path) != "decks" or not name.endswith(".json"):
        return False
    first = os.path.join(shelf, "decks", name[:-5], "1.json")
    if not os.path.exists(first):
        return False
    with open(os.path.join(shelf, path), "rb") as a, open(first, "rb") as b:
        return a.read() == b.read()

if base:
    listed = subprocess.run(["git", "-C", shelf, "ls-tree", "-r", "--name-only", base, "--", "decks", "media"],
                            capture_output=True, text=True, check=True).stdout.split()
    for path in listed:
        before = subprocess.run(["git", "-C", shelf, "show", f"{base}:{path}"], capture_output=True, check=True).stdout
        here = os.path.join(shelf, path)
        if not need(os.path.exists(here), f"{path}: published at {base[:7]}, now removed"):
            continue
        with open(here, "rb") as fh:
            need(fh.read() == before or is_legacy_restored(path),
                 f"{path}: published at {base[:7]}, now changed. Publish a new version instead")

for problem in problems:
    print("✘", problem)
print(f"{len(catalogue['decks'])} decks, {len(problems)} problems")
sys.exit(1 if problems else 0)
