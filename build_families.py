#!/usr/bin/env python3
"""Builds card families from the library index: which cards are the same card in other languages.

A family is one English card (its TCGdex set id and number, e.g. base1-4 for Charizard in Base Set)
with the same card in every other language the library has. It is worked out from index/ alone:

- Sets with the same TCGdex id as an English set (French, German, Italian and the other European
  languages share the English numbering) are linked number for number.
- Asian sets have their own set codes and numbers. Each one is linked to the English set whose card
  names match it best, then card by card by English name (in number order where a set has the same
  name more than once). Only pictures whose files carry the English card name can be linked this way.

Writes:
  index/<game>/families/en/<english set>.json   every card in that English set, with its members
  index/<game>/families/links/<lang>.json       for each set in that language: number -> family
  index/<game>/families/report.txt               how each set was linked, and the sets that weren't

Each member says how it was linked: "number" (same set) or "name" (an Asian set, by English name).

Run it after build_index.py:   python3 build_families.py
"""
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / "index"
GAMES = ["pokemon"]
MIN_SCORE = 0.4        # share of an Asian set's names that must be in the English set
SECOND_SCORE = 0.25    # a second English set, for cards the best one doesn't have
ASIAN = {"ja", "ko", "zh-tw", "zh-cn", "th", "id"}   # own set codes and numbering, even where a code looks English


def number_key(n):
    """'004' -> '4', 'TG05' -> 'TG5', 'SWSH001' -> 'SWSH1'"""
    return re.sub(r"(^|[^0-9])0+(?=\d)", r"\1", str(n or "").strip().upper().replace(" ", ""))


def name_key(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def year_of(row):
    try:
        return int(row.get("year") or 0)
    except ValueError:
        return 0


def load(game, lang):
    base = INDEX / game / lang
    sets = json.loads((base / "sets.json").read_text("utf-8"))
    out = []
    for row in sets:
        f = base / f"{row['id']}.json"
        if not row.get("pictures") or not f.exists():
            continue
        data = json.loads(f.read_text("utf-8"))
        cards = {}                                  # number key -> first picture of that number
        for p in data["pictures"]:
            k = number_key(p.get("n"))
            if k and k not in cards:
                cards[k] = p
        out.append((row, cards))
    return out


def by_name(cards, field):
    """name key -> number keys in number order"""
    out = defaultdict(list)
    for k, p in cards.items():
        nm = name_key(p.get(field) or "")
        if nm:
            out[nm].append(k)
    return out


def main():
    for game in GAMES:
        root = INDEX / game
        langs = [d.name for d in root.iterdir() if d.is_dir() and (d / "sets.json").exists()]
        if "en" not in langs:
            continue
        english = load(game, "en")
        en_by_tcgdex = {(r.get("tcgdex") or "").lower(): (r, c) for r, c in english if r.get("tcgdex")}
        en_names = [(r, c, by_name(c, "name")) for r, c in english]

        def fam_id(row, k):
            return f"{row.get('tcgdex') or row['id']}-{k}"

        families = defaultdict(lambda: defaultdict(list))   # english set id -> number -> members
        report = []
        for lang in sorted(langs):
            if lang == "en":
                continue
            links = {}
            for row, cards in load(game, lang):
                set_links = {}
                twin = None if lang in ASIAN else en_by_tcgdex.get((row.get("tcgdex") or "").lower())
                if twin:                                     # same set, same numbering
                    en_row, en_cards = twin
                    for k, p in cards.items():
                        if k in en_cards:
                            set_links[k] = (en_row, k, "number")
                    how = "same set"
                else:
                    mine = by_name(cards, "en")
                    if not mine:
                        continue
                    y = year_of(row)
                    ranked = []
                    for en_row, en_cards, en_by in en_names:
                        ey = year_of(en_row)
                        if y and ey and not (y - 1 <= ey <= y + 4):
                            continue
                        shared = sum(1 for nm in mine if nm in en_by)
                        if shared:
                            ranked.append((shared / len(mine), shared, en_row, en_by))
                    ranked.sort(key=lambda t: (-t[0], -t[1], year_of(t[2])))
                    picks = [t for i, t in enumerate(ranked[:2])
                             if t[0] >= (MIN_SCORE if i == 0 else SECOND_SCORE) and t[1] >= min(6, len(mine))]
                    if not picks or ranked[0][0] < MIN_SCORE:
                        report.append(f"{lang}/{row['id']}: no English match"
                                      + (f" (best {ranked[0][2]['id']} {ranked[0][0]:.0%})" if ranked else ""))
                        continue
                    for nm, ks in mine.items():
                        for _, _, en_row, en_by in picks:
                            targets = en_by.get(nm)
                            if targets:
                                for i, k in enumerate(ks):   # the same name more than once: in number order
                                    set_links[k] = (en_row, targets[min(i, len(targets) - 1)], "name")
                                break
                    how = " + ".join(f"{t[2]['id']} {t[0]:.0%}" for t in picks)
                for k, (en_row, ek, match) in set_links.items():
                    p = cards[k]
                    families[en_row["id"]][ek].append({
                        "lang": lang, "set": row["id"], "tcgdex": row.get("tcgdex"), "n": p.get("n"),
                        "name": p.get("name"), "setName": row.get("name"), "year": row.get("year"), "match": match})
                if set_links:
                    links[row["id"]] = {k: fam_id(en_row, ek) for k, (en_row, ek, _) in set_links.items()}
                    report.append(f"{lang}/{row['id']}: {len(set_links)}/{len(cards)} linked ({how})")
            out = root / "families" / "links"
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{lang}.json").write_text(json.dumps(links, ensure_ascii=False, separators=(",", ":")), "utf-8")

        out = root / "families" / "en"
        out.mkdir(parents=True, exist_ok=True)
        n_fam = 0
        for en_row, en_cards in english:
            fam = families.get(en_row["id"], {})
            cards = {}
            for k, p in en_cards.items():
                cards[k] = {"name": p.get("name"), "n": p.get("n"), "members": fam.get(k, [])}
                n_fam += 1
            (out / f"{en_row['id']}.json").write_text(json.dumps(
                {"set": en_row["id"], "tcgdex": en_row.get("tcgdex"), "name": en_row.get("name"),
                 "year": en_row.get("year"), "cards": cards}, ensure_ascii=False, separators=(",", ":")), "utf-8")
        (root / "families" / "report.txt").write_text("\n".join(report) + "\n", "utf-8")
        print(f"{game}: {n_fam:,} English cards, {sum(len(v) for f in families.values() for v in f.values()):,} links")


if __name__ == "__main__":
    main()
