#!/usr/bin/env python3
"""Builds the Vellum library index from the card picture library on Google Drive.

Reads every picture under  Vellum Image Database/<Game>/Authentic/<Language>/<Set>/<Print>/  through
Google Drive for desktop, takes each file's Drive id from the file itself (no downloads, no API key),
and writes small JSON files the app reads:

  index/<game>/languages.json            every language, with set and picture counts
  index/<game>/<lang>/sets.json          every set in that language
  index/<game>/<lang>/<set>.json         every picture in that set

Run it again whenever the library changes:   python3 build_index.py
Nothing on the Drive is changed.
"""
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "index"
XATTR = "com.google.drivefs.item-id#S"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

# Library language folders -> the language codes the app uses
LANG_CODE = {
    "English": "en", "French": "fr", "German": "de", "Italian": "it", "Spanish (European)": "es",
    "Spanish (Latin American)": "es-mx", "Portuguese (Brazilian)": "pt-br", "Dutch": "nl", "Polish": "pl",
    "Russian": "ru", "Japanese": "ja", "Korean": "ko", "Chinese (Traditional)": "zh-tw",
    "Chinese (Simplified)": "zh-cn", "Thai": "th", "Indonesian": "id",
}
GAMES = {"Pokemon TCG": "pokemon"}
PRINT_FOLDERS = ("1st Edition", "Shadowless", "Unlimited", "4th Print", "Normal", "Holo", "Reverse Holo",
                 "IR", "SIR", "SR", "RR", "Shiny")


def find_root():
    for p in (os.environ.get("VELLUM_LIBRARY"),
              Path.home() / "Library/CloudStorage/GoogleDrive-admin@vellumtc.com/My Drive/Vellum Image Database",
              Path.home() / "mnt/Vellum Image Database"):
        if p and Path(p).is_dir():
            return Path(p)
    sys.exit("Can't find the Vellum Image Database folder. Set VELLUM_LIBRARY to its path.")


def nfc(s):
    return unicodedata.normalize("NFC", s)


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "set"


def known_sets():
    """Set names and card names from the library fixer (vellum_fix/sets.json), when it's there."""
    for p in (HERE.parent / "vellum_fix" / "sets.json", Path.home() / "Downloads/vellum_fix/sets.json"):
        if p.exists():
            data = json.loads(p.read_text("utf-8"))
            return {nfc(s["folder"].split("/Authentic/", 1)[-1]): s for s in data.values()}
    return {}


def drive_id(path):
    try:
        return os.getxattr(path, XATTR).decode()
    except (OSError, AttributeError):
        return None


NUM_RE = re.compile(r"^(?P<num>[^\s:]+)(?::(?P<total>\S+))?\s+(?P<rest>.+)$")


def parse(stem, set_part, print_folder):
    """'037:146 Arbok XY Normal' -> number, total, card name, print label"""
    m = NUM_RE.match(stem)
    if not m:
        return None, None, stem, print_folder
    num, total, rest = m.group("num"), m.group("total"), m.group("rest")
    i = rest.rfind(" " + set_part + " ") if set_part else -1
    if i >= 0:
        name, label = rest[:i], rest[i + len(set_part) + 2:]
    elif set_part and rest.endswith(" " + set_part):
        name, label = rest[: -len(set_part) - 1], print_folder
    else:
        name, label = rest, print_folder
        for p in sorted(PRINT_FOLDERS, key=len, reverse=True):
            if rest.endswith(" " + p):
                name, label = rest[: -len(p) - 1], p
                break
    return num, total, name.strip(), label.strip() or print_folder


def num_sort(n):
    m = re.match(r"^([A-Za-z]*)(\d+)(.*)$", n or "")
    return (m.group(1), int(m.group(2)), m.group(3)) if m else (n or "", 0, "")


def main():
    root = find_root()
    sets_info = known_sets()
    t0 = time.time()
    total = 0
    for game_folder, game in GAMES.items():
        auth = root / game_folder / "Authentic"
        if not auth.is_dir():
            continue
        langs = []
        for lang_dir in sorted(p for p in auth.iterdir() if p.is_dir()):
            lang_name = nfc(lang_dir.name)
            code = LANG_CODE.get(lang_name, slug(lang_name))
            out_dir = OUT / game / code
            out_dir.mkdir(parents=True, exist_ok=True)
            set_rows, used = [], set()
            for set_dir in sorted(p for p in lang_dir.iterdir() if p.is_dir()):
                folder = nfc(set_dir.name)
                m = re.match(r"^(\d{4})\s+(.*)$", folder)
                year, set_part = (m.group(1), m.group(2)) if m else ("", folder)
                info = sets_info.get(f"{lang_name}/{folder}", {})
                sid = slug(info.get("id") or set_part)
                while sid in used:
                    sid += "-2"
                used.add(sid)
                cards_info = info.get("cards", {}) if isinstance(info.get("cards"), dict) else {}
                pics, prints = [], Counter()
                for print_dir in sorted(p for p in set_dir.iterdir() if p.is_dir()):
                    pf = nfc(print_dir.name)
                    for f in sorted(print_dir.iterdir()):
                        if f.suffix.lower() not in IMAGE_EXT or f.name.startswith("."):
                            continue
                        num, tot, name, label = parse(nfc(f.stem), set_part, pf)
                        ci = cards_info.get(re.sub(r"^0+(?=\d)", "", num or ""), {}) if num else {}
                        native, english = name, ""
                        if ci.get("name") and ci.get("english") and ci["name"] != ci["english"] \
                                and name == f"{ci['name']} {ci['english']}":
                            native, english = ci["name"], ci["english"]
                        pic = {"n": num, "of": tot, "name": native, "print": label, "group": pf,
                               "id": drive_id(f), "ext": f.suffix.lower().lstrip(".")}
                        if english:
                            pic["en"] = english
                        try:
                            pic["kb"] = round(f.stat().st_size / 1024)
                        except OSError:
                            pass
                        pics.append({k: v for k, v in pic.items() if v not in (None, "")})
                        prints[label] += 1
                pics.sort(key=lambda p: (num_sort(p.get("n")), p.get("print", "")))
                row = {"id": sid, "year": year, "name": info.get("name") or set_part, "folder": folder,
                       "pictures": len(pics), "prints": dict(prints)}
                if info.get("english") and info.get("english") != row["name"]:
                    row["en"] = info["english"]
                if info.get("total"):
                    row["total"] = info["total"]
                if info.get("id"):
                    row["tcgdex"] = info["id"]
                set_rows.append(row)
                (out_dir / f"{sid}.json").write_text(
                    json.dumps({"set": row, "lang": code, "pictures": pics}, ensure_ascii=False, separators=(",", ":")),
                    "utf-8")
                total += len(pics)
            set_rows.sort(key=lambda r: (r["year"], r["name"]))
            (out_dir / "sets.json").write_text(json.dumps(set_rows, ensure_ascii=False, indent=0), "utf-8")
            langs.append({"code": code, "name": lang_name, "sets": len(set_rows),
                          "pictures": sum(r["pictures"] for r in set_rows)})
            print(f"  {lang_name}: {len(set_rows)} sets, {langs[-1]['pictures']:,} pictures")
        (OUT / game / "languages.json").write_text(json.dumps(langs, ensure_ascii=False, indent=1), "utf-8")
    (OUT / "built.json").write_text(json.dumps({"built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                "pictures": total}, indent=1), "utf-8")
    print(f"Done: {total:,} pictures in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
