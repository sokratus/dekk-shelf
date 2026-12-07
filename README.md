# Dekk shelf

The ready-made decks behind **Find a deck** in Dekk. The app ships `catalogue.json` and the starter deck, and downloads every other deck from here when you tap *Add & start*:

```
https://sokratus.github.io/dekk-shelf/catalogue.json
https://sokratus.github.io/dekk-shelf/decks/<id>.json
```

Each deck file is checked against the `sha256` in the catalogue before Dekk adds it.

| Deck | Cards | Source |
|---|---|---|
| German A1, A2, B1, B2 | 503 / 1,013 / 1,538 / 2,087 | Roots First |
| German B2 · Part 1 and Part 2 | 776 / 776 | German Vocabulary Anki Decks |
| German for the driving test | 350 | German Vocabulary Anki Decks |

## Credits and licence

The deck content is shared under **[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)**. It has been modified: it is converted to Dekk's card format, articles and plurals are split into their own fields, markup is removed, and audio is left out.

- **Roots First** by Blake Caldwell: <https://github.com/wblakecaldwell/anki-german-roots-first> (CC BY-SA 4.0). It draws on Wiktionary via kaikki.org (CC BY-SA), [wordfreq](https://github.com/rspeer/wordfreq) (CC BY-SA 4.0, built from SUBTLEX, OpenSubtitles, Google Books Ngrams and others), and the Leipzig Corpora Collection (CC BY 4.0).
- **German Vocabulary Anki Decks** by Sajjad Salem: <https://github.com/salemsajjad/german-anki-decks> (CC BY-SA 4.0). Only the B2 and driving-test decks are used here.

These decks contain no exam-board word lists.

`scripts/make_shelf.py` rebuilds everything from the sources: `python3 -I scripts/make_shelf.py <salem_dir> .`
