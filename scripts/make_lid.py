"""Builds the "Leben in Deutschland" decks: the official question catalogue of the German
citizenship and integration-course test, one deck per Bundesland (the 300 general questions
and that state's 10).

    python3 -I scripts/make_lid.py <EinbTestV.pdf> <gesamtfragenkatalog.pdf> <out_dir>

Needs PyMuPDF and Pillow (pip install pymupdf pillow).

Sources, all official:
- The questions: Anlage 1 of the Einbürgerungstestverordnung (EinbTestV), as published at
  https://www.gesetze-im-internet.de/einbtestv/EinbTestV.pdf. A federal ordinance has no
  copyright (§ 5 Abs. 1 UrhG).
- The answers, in the wording the test uses, and which one is right: the BAMF's own practice
  site (https://oet.bamf.de), kept in scripts/shelf-data/lid-answers.json. Two answers were
  updated there in 2025 (the chancellor, the largest parliamentary groups); the ordinance's
  consolidated text still has the old ones.
- The pictures (coats of arms, flags, maps, the ballot paper): the BAMF's Gesamtfragenkatalog,
  https://www.bamf.de/SharedDocs/Anlagen/DE/Integration/Einbuergerung/gesamtfragenkatalog-lebenindeutschland.pdf
  The catalogue's five press photos (questions 55, 70, 181, 216, 235) are credited to the
  Bundestag and the Bundesregierung and are left out: 55 and 216 take freely licensed photos
  of the same places from Wikimedia Commons (PHOTOS below, credited in the README); 70, 181
  and 235 describe their photo in the question and go without one.
- The English under each question and answer (`translation`, `optionsTranslation`): Dekk's
  own translation, kept in scripts/shelf-data/lid-english.json by card id, the answers in
  the order of lid-answers.json (null for a picture).

Cards are multiple choice (`kind: "quiz"`, deck format 2): the question in `prompt`, the
four answers in `options` (separated by |), the right one in `back`. An answer that's a
picture is the picture's marker (\x06name\x06). `front` is the question, with its picture,
for apps that show cards as front and back. Card ids are the catalogue's numbers and never
change: lid-001 … lid-300, and lid-<state>-01 … lid-<state>-10.

Like make_shelf.py, a deck whose cards changed gets the next version in a new file; published
files are never rewritten. Pictures are named by question and never change either.
"""
import hashlib, io, json, os, re, sys, urllib.request

import pymupdf
from PIL import Image

law_pdf, bamf_pdf, out = sys.argv[1:4]
HERE = os.path.dirname(os.path.abspath(__file__))
FORMAT = 2
GROUP = "leben-in-deutschland"
GROUP_TITLE = "Leben in Deutschland"

STATES = {
    "Baden-Württemberg": "bw", "Bayern": "by", "Berlin": "be", "Brandenburg": "bb", "Bremen": "hb",
    "Hamburg": "hh", "Hessen": "he", "Mecklenburg-Vorpommern": "mv", "Niedersachsen": "ni",
    "Nordrhein-Westfalen": "nw", "Rheinland-Pfalz": "rp", "Saarland": "sl", "Sachsen": "sn",
    "Sachsen-Anhalt": "st", "Schleswig-Holstein": "sh", "Thüringen": "th",
}

SOURCE = {
    "name": "Gesamtfragenkatalog „Leben in Deutschland“",
    "author": "Bundesamt für Migration und Flüchtlinge",
    "licence": "Public domain",
    "url": "https://www.bamf.de/SharedDocs/Anlagen/DE/Integration/Einbuergerung/gesamtfragenkatalog-lebenindeutschland.html",
}

# Freely licensed photos in place of the catalogue's press photos.
PHOTOS = {
    55: ("Berlín, Reichstag 1.jpg", "LBM1948", "CC BY-SA 4.0"),
    216: ("2020-02-13 Deutscher Bundestag IMG 3438 by Stepro.jpg", "Steffen Prößdorf", "CC BY-SA 4.0"),
}
# Press photos left out: the question says what the photo shows.
NO_PHOTO = {70, 181, 235}

# Where the ordinance's PDF runs things into a question: the end of the question before,
# or the numbers under pictures.
def tidy(q):
    q = re.sub(r"^November 187\.\s*", "", q)
    q = re.sub(r"\s*(?:[①②③④]\s*)+$", "", q)
    q = re.sub(r"\?\s+1 2 3 4$", "?", q)
    return q


# Slips in the practice site's wording.
FIXES = {"Versícherungspflicht": "Versicherungspflicht", "Niedersachen,": "Niedersachsen,"}


# MARK: Questions, from the ordinance

def law_questions(path):
    lines = [p.get_text() for p in pymupdf.open(path)]
    lines = "\n".join(lines).split("\n")
    start = next(i for i, l in enumerate(lines) if l.strip() == "Allgemeine Fragen")
    end = next(i for i, l in enumerate(lines) if l.startswith("Anlage 2") and "Rahmencurriculum" in l)
    body = [l.strip() for l in lines[start + 1:end]
            if not re.match(r"- Seite \d+ von \d+ -", l.strip())
            and not l.strip().startswith(("Ein Service des Bundes", "sowie des Bundesamts"))]
    found, section, expect, cur = {}, "I", 1, None
    for s in body:
        m = re.match(r"Fragen für das Bundesland (.+)", s)
        if m:
            section, expect, cur = m.group(1).strip(), 1, None
            continue
        m = re.match(r"^(\d+)\.\s*(.*)$", s)
        # The ordinance misnumbers one question (Brandenburg's third is "2."): a number after
        # a full set of answers starts the next question whatever it says.
        if m and (int(m.group(1)) == expect or (cur and len(cur["opts"]) >= 4 and int(m.group(1)) <= (300 if section == "I" else 10))):
            cur = found[(section, expect)] = {"q": [m.group(2)] if m.group(2) else [], "opts": []}
            expect += 1
            continue
        if cur is None or not s or s == "Teil II":
            continue
        if s[0] in "□☐":
            cur["opts"].append([s[1:].strip()] if s[1:].strip() else [])
        elif cur["opts"]:
            cur["opts"][-1].append(s)
        else:
            cur["q"].append(s)
    return {k: " ".join(x for x in v["q"] if x).strip() for k, v in found.items()}


def answer(text):
    for wrong, right in FIXES.items():
        text = text.replace(wrong, right)
    text = re.sub(r"(\w)/ (\w)", r"\1 / \2", text)   # "Minister/ Ministerin"
    text = re.sub(r"(\w) /(\w)", r"\1 / \2", text)   # "Zeitarbeiter /Zeitarbeiterinnen"
    text = re.sub(r'"([^"]+)"', r"„\1“", text)
    return re.sub(r"\s+", " ", text).strip()


# MARK: Pictures, from the BAMF catalogue

def bamf_pictures(path):
    """{(section, number): [Pixmap…]} in the order the catalogue numbers them (left to right)."""
    doc = pymupdf.open(path)
    found, section, cur = {}, "I", None
    for page in doc:
        items = []
        for b in page.get_text("dict")["blocks"]:
            if b["type"] == 0:
                items.append((b["bbox"][1], 0, " ".join(s["text"] for l in b["lines"] for s in l["spans"]).strip()))
        for info in page.get_image_info(xrefs=True):
            x0, y0, x1, y1 = info["bbox"]
            if x1 - x0 >= 15 and y1 - y0 >= 15 and y0 >= 130:   # not the BAMF logo at the top
                items.append((y0, 1, info))
        for _, kind, v in sorted(items, key=lambda x: (x[0], x[1])):
            if kind == 0:
                m = re.search(r"Fragen für das Bundesland (.+)", v)
                if m: section = m.group(1).strip()
                m = re.match(r"Aufgabe (\d+)", v)
                if m: cur = (section, int(m.group(1)))
            else:
                found.setdefault(cur, []).append(v)
    pictures = {}
    for key, infos in found.items():
        pixmaps = []
        for info in sorted(infos, key=lambda i: i["bbox"][0]):
            pix = pymupdf.Pixmap(doc, info["xref"])
            mask = doc.xref_get_key(info["xref"], "SMask")
            if mask[0] == "xref":
                pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, int(mask[1].split()[0])))
            if pix.n - pix.alpha >= 4:
                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            pixmaps.append(pix)
        pictures[key] = pixmaps
    return pictures


def png(pix, colours, longest=1400):
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    image.thumbnail((longest, longest), Image.LANCZOS)
    if image.mode == "RGBA":
        image = image.quantize(colours, method=Image.Quantize.FASTOCTREE)
    else:
        image = image.convert("RGB").quantize(colours)
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def commons(title, cache):
    path = os.path.join(cache, hashlib.sha1(title.encode()).hexdigest() + ".jpg")
    if not os.path.exists(path):
        api = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "titles": "File:" + title, "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 1600, "format": "json"})
        get = lambda url: urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "DekkShelfBuilder/1.0"})).read()
        info = next(iter(json.loads(get(api))["query"]["pages"].values()))["imageinfo"][0]
        with open(path, "wb") as fh:
            fh.write(get(info["thumburl"]))
    image = Image.open(path).convert("RGB")
    image.thumbnail((1600, 1600), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82, optimize=True)
    return buffer.getvalue()


import urllib.parse

media_dir = os.path.join(out, "media")
os.makedirs(media_dir, exist_ok=True)
media = {}       # name → bytes, as published
by_digest = {}   # the same picture twice (the eagle in 21 and 209) is one file


def publish(name, data):
    digest = hashlib.sha256(data).hexdigest()
    if digest in by_digest:
        return by_digest[digest]
    path = os.path.join(media_dir, name)
    if os.path.exists(path):
        # Published pictures never change.
        with open(path, "rb") as fh:
            data = fh.read()
    else:
        with open(path, "wb") as fh:
            fh.write(data)
    media[name] = data
    by_digest[digest] = by_digest[hashlib.sha256(data).hexdigest()] = name
    return name


def marker(name):
    return f"\x06{name}\x06"


# MARK: Cards

questions = law_questions(law_pdf)
with open(os.path.join(HERE, "shelf-data", "lid-english.json"), encoding="utf-8") as fh:
    english = json.load(fh)
with open(os.path.join(HERE, "shelf-data", "lid-answers.json"), encoding="utf-8") as fh:
    answers = json.load(fh)
pictures = bamf_pictures(bamf_pdf)
cache = os.path.join(HERE, "..", ".cache")
os.makedirs(cache, exist_ok=True)
assert len(questions) == 460 and len(answers) == 460, (len(questions), len(answers))


def card(section, n):
    state = STATES.get(section)
    cid = f"lid-{n:03d}" if state is None else f"lid-{state}-{n:02d}"
    q = tidy(questions[(section, n)])
    a = answers[f"{section}|{n}"]
    options = [answer(x) for x in a["answers"]]
    en = english[cid]
    assert len(en["options"]) == 4 and not any("|" in (e or "") for e in en["options"]), cid
    assert len(options) == 4 and all(options) and not any("|" in o for o in options), cid
    picture = None
    shown = pictures.get((section, n), [])
    if state is None and n in PHOTOS:
        picture = publish(f"shelf-lid-{n:03d}.jpg", commons(PHOTOS[n][0], cache))
    elif state is None and n in NO_PHOTO:
        pass
    elif len(shown) == 4 and options == ["1", "2", "3", "4"]:
        # Four pictures to pick from: the answers are the pictures.
        options = [marker(publish(f"shelf-{cid}-{i + 1}.png", png(p, 256))) for i, p in enumerate(shown)]
    elif len(shown) == 1:
        picture = publish(f"shelf-{cid}.png", png(shown[0], 64 if state else 128))
    else:
        assert not shown, (cid, len(shown))
    data = {
        "id": cid,
        "front": (marker(picture) + "\n" if picture else "") + q,
        "back": options[a["correct"]],
        "kind": "quiz",
        "prompt": q,
        "options": "|".join(options),
        "eyebrow": f"Frage {n}" if state is None else f"{section} · Frage {n}",
        # English under the question and each answer, on the back.
        "translation": en["prompt"],
        "optionsTranslation": "|".join(e or "" for e in en["options"]),
        "tags": "leben-in-deutschland" + ("" if state is None else f" {state}"),
    }
    return data


general = [card("I", n) for n in range(1, 301)]
cat_path = os.path.join(out, "catalogue.json")
with open(cat_path, encoding="utf-8") as fh:
    catalogue = json.load(fh)
known = {e["id"]: e for e in catalogue["decks"]}

for section, state in STATES.items():
    own = [card(section, n) for n in range(1, 11)]
    # The state's questions among the general ones, one after every 30, so they come up
    # through the deck rather than all at its end.
    cards = []
    for i, c in enumerate(general):
        cards.append(c)
        if (i + 1) % 30 == 0:
            cards.append(own[(i + 1) // 30 - 1])
    deck_id = f"lid-{state}"
    names = sorted({n for c in cards for n in re.findall("\x06([^\x06]+)\x06", c["front"] + c["options"])})
    deck_media = [{"name": n, "bytes": len(media[n]), "sha256": hashlib.sha256(media[n]).hexdigest()} for n in names]
    title = f"{GROUP_TITLE} · {section}"
    body = json.dumps({"format": FORMAT, "id": deck_id, "title": title, "language": "de", "cards": cards, "media": deck_media},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sha = hashlib.sha256(body).hexdigest()
    capital = own[6]
    peek = [
        {"front": "Grundgesetz", "back": questions[("I", 11)], "label": "Frage 11"},
        {"front": "1949", "back": questions[("I", 169)], "label": "Frage 169"},
        {"front": capital["back"].rstrip("."), "back": capital["prompt"], "label": f"{section} · Frage 7"},
    ]
    entry = known.get(deck_id)
    if entry is None:
        entry = known[deck_id] = {"id": deck_id, "version": 0, "sha256": None}
        catalogue["decks"].append(entry)
    changed = entry["sha256"] != sha
    entry.update({
        "title": title,
        "subtitle": f"The citizenship test: all 300 questions, and 10 on {section}",
        "language": "de", "level": None, "cardCount": len(cards), "bytes": len(body), "sha256": sha,
        "version": entry["version"] + 1 if changed else entry["version"],
        "source": SOURCE, "peek": peek, "starter": False, "topic": "citizenship",
        # Apps that don't know multiple choice (deck format 1) leave these decks out.
        "minFormat": FORMAT,
        # Find a deck shows the group as one deck and asks for the Bundesland.
        "group": GROUP, "groupTitle": GROUP_TITLE, "variant": section,
        "groupSubtitle": "The citizenship test: all 300 questions, and 10 on your Bundesland",
    })
    os.makedirs(os.path.join(out, "decks", deck_id), exist_ok=True)
    path = os.path.join(out, "decks", deck_id, f"{entry['version']}.json")
    with open(path, "wb") as fh:
        fh.write(body)
    # Apps from before versioned files download decks/<id>.json: version 1, for good.
    legacy = os.path.join(out, "decks", f"{deck_id}.json")
    if entry["version"] == 1 and not os.path.exists(legacy):
        with open(legacy, "wb") as fh:
            fh.write(body)
    print(f"{deck_id:8} {len(cards):4} cards {len(body) / 1024:6.0f} KB {len(names):3} pictures "
          f"{sum(m['bytes'] for m in deck_media) / 1e6:5.1f} MB  v{entry['version']}{'  changed' if changed else ''}")

with open(cat_path, "w", encoding="utf-8") as fh:
    json.dump(catalogue, fh, ensure_ascii=False, indent=1)
