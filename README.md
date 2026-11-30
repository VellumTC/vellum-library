# Vellum library

The index of the Vellum card picture library: every authentic card picture in the
"Vellum Image Database" on Google Drive, listed by game, language, set and print, with each
picture's Drive file id. The Vellum TC app reads this index to show the library's own pictures
on its cards (see `server/libraryIndex.ts` in the app).

No pictures are stored here, only the index. The pictures stay on the Drive.

## Layout

```
index/built.json                         when the index was built, and how many pictures
index/pokemon/languages.json             every language, with set and picture counts
index/pokemon/<lang>/sets.json           every set in that language
index/pokemon/<lang>/<set id>.json       every picture in that set
index/pokemon/families/en/<set id>.json  card families: each English card with the same card in other languages
index/pokemon/families/links/<lang>.json each language's sets: number -> family (e.g. "base1-4")
index/pokemon/families/report.txt        how each set was linked, and the sets that weren't
```

A set file looks like this:

```json
{
  "set": { "id": "base1", "year": "1999", "name": "Base Set", "folder": "1999 Base Set",
           "pictures": 408, "prints": { "Unlimited Holo": 16, "Unlimited": 86 }, "total": 102,
           "tcgdex": "base1" },
  "lang": "en",
  "pictures": [
    { "n": "004", "of": "102", "name": "Charizard", "print": "Unlimited Holo",
      "group": "Unlimited", "id": "<drive file id>", "ext": "jpg", "kb": 186 }
  ]
}
```

- `n` is the number as printed (`004`, `TG05`, `H18`); `of` is the set total when the card shows one.
- `print` is the print folder; `group` is the print without "Holo" (for example 1st Edition, Shadowless).
- `tcgdex` is the set's TCGdex id, which is how the app matches its cards to the library.

Language codes: en, fr, de, it, es, es-mx, pt-br, nl, pl, ru, ja, ko, zh-tw, zh-cn, th, id.

## Card families

A family is one English card (TCGdex set id and number, such as `base1-4` for Base Set Charizard)
with the same card in every other language the library has. European sets share the English
numbering, so they link number for number ("match": "number"). Asian sets have their own codes and
numbers, so each is linked to the English set whose card names match best, then card by card by
English name ("match": "name").

## Fake-card model training set

`build_dataset.py` (on the Mac) builds the Roboflow classification set: `real/` (a spread of the
authentic library across languages, eras and prints, plus phone photos of genuine cards in
`Pokemon TCG/Training/Genuine photos`), `fake/` (`Counterfeit/Obvious` and `Counterfeit/Convincing`)
and `fan-made/` (`Counterfeit/Fan-made`), zipped as `~/Downloads/vellum-dataset-pokemon.zip`.

## Rebuilding

On the Mac with Google Drive for desktop running:

```
python3 build_index.py
python3 build_families.py
```

It reads each file's Drive id from the file itself (no downloads, no API key) and rewrites
`index/`; `build_families.py` then works out the families from it. Nothing on the Drive is changed. Then commit and push the new index.
