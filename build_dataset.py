#!/usr/bin/env python3
"""Builds the training set for Vellum's fake-card model (Roboflow, single-label classification).

Classes, one folder each, the layout Roboflow takes for classification uploads:
  real/       genuine cards: a spread from the authentic library (languages, eras, prints), plus any
              phone photos of genuine cards in Pokemon TCG/Training/Genuine photos
  fake/       Pokemon TCG/Counterfeit/Obvious and Counterfeit/Convincing
  fan-made/   Pokemon TCG/Counterfeit/Fan-made

Writes ~/Downloads/vellum-dataset/pokemon/<class>/..., a manifest.csv, and vellum-dataset-pokemon.zip
to upload to Roboflow. Pictures are copied (resized to at most 1024 px when Pillow is installed);
nothing on the Drive is changed. Copying a picture that's only in the cloud downloads it to this Mac
first, so the first run takes a while (about 600 pictures, roughly 150 MB).

  python3 build_dataset.py              600 real pictures (the default)
  python3 build_dataset.py --real 1000  more real pictures

A note on balance: the authentic library is mostly clean scans, and fakes are phone photos. A model
can learn "scan or photo" instead of "real or fake", so phone photos of genuine cards (Training/
Genuine photos) matter as much as the fakes.
"""
import csv
import os
import random
import re
import shutil
import sys
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
OUT = Path.home() / "Downloads" / "vellum-dataset" / "pokemon"


def find_root():
    for p in (os.environ.get("VELLUM_LIBRARY"),
              Path.home() / "Library/CloudStorage/GoogleDrive-admin@vellumtc.com/My Drive/Vellum Image Database",
              Path.home() / "mnt/Vellum Image Database"):
        if p and Path(p).is_dir():
            return Path(p)
    sys.exit("Can't find the Vellum Image Database folder. Set VELLUM_LIBRARY to its path.")


def pictures(folder):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in IMAGE_EXT and not p.name.startswith("."))


def print_class(path):
    s = str(path).lower()
    if "reverse" in s:
        return "reverse"
    if "holo" in s or "/ir/" in s or "/sir/" in s:
        return "holo"
    return "normal"


def era(set_folder):
    m = re.match(r"^\(?(\d{4})", set_folder)
    y = int(m.group(1)) if m else 0
    return "unknown" if not y else "1990s" if y < 2000 else f"{y // 5 * 5}s"


def real_spread(auth, n, seed=7):
    """n pictures spread across language, era and print, the same choice every run"""
    buckets = defaultdict(list)
    for lang_dir in sorted(p for p in auth.iterdir() if p.is_dir()):
        for set_dir in sorted(p for p in lang_dir.iterdir() if p.is_dir()):
            for pic in pictures(set_dir):
                buckets[(lang_dir.name, era(set_dir.name), print_class(pic))].append(pic)
    rng = random.Random(seed)
    for v in buckets.values():
        rng.shuffle(v)
    keys = sorted(buckets)
    rng.shuffle(keys)
    chosen = []
    while len(chosen) < n and any(buckets[k] for k in keys):
        for k in keys:
            if buckets[k] and len(chosen) < n:
                chosen.append(buckets[k].pop())
    return chosen


def safe(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:120]


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((1024, 1024))
            im.save(dst.with_suffix(".jpg"), quality=90)
            return dst.with_suffix(".jpg")
    except Exception:
        shutil.copy2(src, dst)
        return dst


def main():
    n_real = int(sys.argv[sys.argv.index("--real") + 1]) if "--real" in sys.argv else 600
    root = find_root() / "Pokemon TCG"
    if OUT.exists():
        shutil.rmtree(OUT)
    plan = [("real", p, "library") for p in real_spread(root / "Authentic", n_real)]
    plan += [("real", p, "genuine photo") for p in pictures(root / "Training" / "Genuine photos")]
    plan += [("fake", p, "obvious") for p in pictures(root / "Counterfeit" / "Obvious")]
    plan += [("fake", p, "convincing") for p in pictures(root / "Counterfeit" / "Convincing")]
    plan += [("fan-made", p, "fan-made") for p in pictures(root / "Counterfeit" / "Fan-made")]
    rows, counts = [], defaultdict(int)
    for i, (cls, src, kind) in enumerate(plan, 1):
        dst = OUT / cls / f"{i:05d}_{safe(src.stem)}{src.suffix.lower()}"
        try:
            made = copy(src, dst)
        except OSError as e:
            print(f"  skipped {src.name}: {e}")
            continue
        counts[cls] += 1
        rows.append({"file": f"{cls}/{made.name}", "class": cls, "kind": kind, "source": str(src.relative_to(root))})
        if i % 50 == 0:
            print(f"  {i}/{len(plan)}")
    with open(OUT / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["file", "class", "kind", "source"])
        w.writeheader()
        w.writerows(rows)
    zip_path = OUT.parent / "vellum-dataset-pokemon.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(OUT))
    print("Done: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + f"\nUpload {zip_path} to Roboflow.")
    if counts["fake"] < 200:
        print(f"Only {counts['fake']} fakes so far: the model needs 200 or more (scan fakes into the counterfeit database first).")


if __name__ == "__main__":
    main()
