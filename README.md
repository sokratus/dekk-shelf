# Dekk shelf

The ready-made decks behind **Find a deck** in Dekk. The app ships `catalogue.json` and the starter deck, and downloads every other deck from here when you tap *Add & start*:

```
https://sokratus.github.io/dekk-shelf/decks/<id>/<version>.json
https://sokratus.github.io/dekk-shelf/media/<name>
```

Each deck file is checked against the `sha256` in the catalogue the app carries before Dekk adds it.

## The publishing rule: never change a published file

Every copy of Dekk out there carries its own catalogue, with each deck's version and checksum, and downloads exactly that version. So:

- **A published file is never rewritten or removed.** A corrected deck is a new `version`, written to a new `decks/<id>/<version>.json`; the old versions stay where they are. The builders do this.
- **`decks/<id>.json` is version 1, for good.** Apps from before versioned files (build 248 and earlier) download that path, so it stays byte for byte the same as `decks/<id>/1.json`.
- **Pictures** in `media/` are never changed either; a new picture gets a new name.
- **The catalogue only gains fields.** Apps ignore fields they don't know; never rename or remove one, or change what one means.
- **Check before publishing:** `python3 -I scripts/check_shelf.py . --base origin/main`. It fails if a deck wouldn't read in Dekk (missing file, checksum, a missing or mistyped field, a missing picture) or if a published file changed. The same check runs on every push and pull request.

Dekk also has a test that downloads and reads every deck in its catalogue from here, so an app build can't ship with a catalogue the shelf doesn't serve.

| Deck | Cards | Source |
|---|---|---|
| German A1, A2, B1, B2 | 498 / 990 / 1,474 / 2,001 | Roots First |
| German B2 · Part 1 and Part 2 | 775 / 775 | German Vocabulary Anki Decks |
| German for the driving test | 350 | German Vocabulary Anki Decks |
| German in sentences · A1, A2, B1 | 500 / 477 / 500 | Tatoeba |

## Credits and licence

The word decks are shared under **[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)**. It has been modified: it is converted to Dekk's card format, articles and plurals are split into their own fields, markup is removed, and audio is left out.

- **Roots First** by Blake Caldwell: <https://github.com/wblakecaldwell/anki-german-roots-first> (CC BY-SA 4.0). It draws on Wiktionary via kaikki.org (CC BY-SA), [wordfreq](https://github.com/rspeer/wordfreq) (CC BY-SA 4.0, built from SUBTLEX, OpenSubtitles, Google Books Ngrams and others), and the Leipzig Corpora Collection (CC BY 4.0). Modified by Dekk: meanings shortened, plurals and examples corrected, some cards left out, British spelling (see scripts/shelf-data/german-fixes.tsv).
- **German Vocabulary Anki Decks** by Sajjad Salem: <https://github.com/salemsajjad/german-anki-decks> (CC BY-SA 4.0). Only the B2 and driving-test decks are used here. Modified by Dekk: one word per card, meanings shortened, two duplicates left out.

The sentence decks (`sentences-*`) are shared under **[CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/)**, like their source:

- **Tatoeba** (<https://tatoeba.org>): German sentences and their English translations, by Tatoeba's contributors. `credits/<deck>.tsv` names the author of every sentence, and each card's id (`tatoeba-<id>`) links back to `https://tatoeba.org/sentences/show/<id>`. Sentences are picked and ordered by difficulty using [wordfreq](https://github.com/rspeer/wordfreq) (CC BY-SA 4.0); none of its data ships in the decks. Some sentences are left out or corrected (today's spelling, mended translations); `credits/<deck>.tsv` marks each edited sentence.

These decks contain no exam-board word lists.

`scripts/make_shelf.py` rebuilds the word decks: `python3 -I scripts/make_shelf.py <salem_dir> .`
`scripts/make_sentences.py` rebuilds the sentence decks from Tatoeba's per-language exports: `python3 -I scripts/make_sentences.py <tatoeba_dir> .`
`scripts/sentence_fixes.py` applies the corrections in `scripts/shelf-data/sentence-fixes.tsv` to the sentence decks: `python3 -I scripts/sentence_fixes.py .` (pass `-` as `<salem_dir>` to `make_shelf.py` to rebuild only the Roots First decks).
