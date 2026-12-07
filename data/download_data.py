#!/usr/bin/env python3
"""Download the Amazon Reviews 2023 Grocery and Gourmet Food files into data/raw/.

Files (from the McAuley Lab dataset on Hugging Face, pinned to one revision):

* Grocery_and_Gourmet_Food.5core.csv
    5-core ratings: every user and every item has at least 5 ratings.
    Columns: user_id, parent_asin, rating, timestamp  (~229 MB)
* meta_Grocery_and_Gourmet_Food.jsonl
    Item metadata, one JSON object per line (title, description,
    categories, price, images, ...).  (~1.4 GB)

Every file is checked against a fixed SHA-256 hash, so all teammates end up
with exactly the same bytes. Downloads resume if they are interrupted.

Uses only the Python standard library (Python 3.8+). Usage:

    python data/download_data.py            # download what is missing
    python data/download_data.py --verify   # only check existing files
    python data/download_data.py --force    # download everything again
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# Pinned Hugging Face revision of McAuley-Lab/Amazon-Reviews-2023.
# Changing it may change the files; update the hashes below if you do.
REVISION = "2b6d039ed471f2ba5fd2acb718bf33b0a7e5598e"
BASE_URL = f"https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/{REVISION}"

FILES = [
    {
        "name": "Grocery_and_Gourmet_Food.5core.csv",
        "url": f"{BASE_URL}/benchmark/5core/rating_only/Grocery_and_Gourmet_Food.csv",
        "size": 229_036_007,
        "sha256": "193ad9f17377666565dae8f5500e1355ca5182534557798e0bf024aa2b991595",
    },
    {
        "name": "meta_Grocery_and_Gourmet_Food.jsonl",
        "url": f"{BASE_URL}/raw/meta_categories/meta_Grocery_and_Gourmet_Food.jsonl",
        "size": 1_382_105_675,
        "sha256": "ed9b24ea707f7010b5cb321462a8e896ad1fcd59620fbc55f05084c3da59842e",
    },
]

RAW_DIR = Path(__file__).resolve().parent / "raw"
CHUNK = 1024 * 1024  # 1 MiB
RETRIES = 5


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def is_valid(path: Path, spec: dict) -> bool:
    if not path.exists() or path.stat().st_size != spec["size"]:
        return False
    print(f"  checking SHA-256 of {path.name} ...", flush=True)
    return sha256_of(path) == spec["sha256"]


def download(spec: dict) -> None:
    """Stream the file to <name>.part (resuming if possible), then rename."""
    dest = RAW_DIR / spec["name"]
    part = dest.with_name(dest.name + ".part")
    total = spec["size"]

    for attempt in range(1, RETRIES + 1):
        have = part.stat().st_size if part.exists() else 0
        if have > total:  # corrupt leftover
            part.unlink()
            have = 0
        if have == total:
            break

        req = urllib.request.Request(spec["url"], headers={"User-Agent": "nabd-data-downloader/1.0"})
        if have:
            req.add_header("Range", f"bytes={have}-")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                if have and resp.status != 206:  # server ignored Range: start over
                    have = 0
                mode = "ab" if have else "wb"
                done, start, last = have, time.time(), 0.0
                with part.open(mode) as out:
                    while True:
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        now = time.time()
                        if now - last > 0.5 or done == total:
                            speed = (done - have) / max(now - start, 1e-6)
                            print(
                                f"\r  {done / total:6.1%}  {human(done)} / {human(total)}  {human(speed)}/s   ",
                                end="",
                                flush=True,
                            )
                            last = now
                print()
            if part.stat().st_size == total:
                break
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            print(f"\n  attempt {attempt}/{RETRIES} failed: {exc}")
            if attempt == RETRIES:
                raise SystemExit(f"Could not download {spec['name']}. Run the script again to resume.")
            time.sleep(min(2**attempt, 30))

    print(f"  checking SHA-256 of {dest.name} ...", flush=True)
    digest = sha256_of(part)
    if digest != spec["sha256"]:
        part.unlink()
        raise SystemExit(
            f"SHA-256 mismatch for {spec['name']}:\n  expected {spec['sha256']}\n  got      {digest}\n"
            "The partial file was deleted. Run the script again."
        )
    os.replace(part, dest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true", help="only check files already in data/raw")
    group.add_argument("--force", action="store_true", help="delete and download every file again")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    total = sum(f["size"] for f in FILES)
    print(f"Target folder: {RAW_DIR}  (about {human(total)} in total)\n")

    ok = True
    for spec in FILES:
        dest = RAW_DIR / spec["name"]
        print(f"* {spec['name']}")
        if args.force:
            dest.unlink(missing_ok=True)
            dest.with_name(dest.name + ".part").unlink(missing_ok=True)
        elif is_valid(dest, spec):
            print("  OK (already downloaded)")
            continue

        if args.verify:
            print("  MISSING or DIFFERENT")
            ok = False
            continue

        dest.unlink(missing_ok=True)
        download(spec)
        print("  OK (downloaded and verified)")

    print("\nAll files present and verified." if ok else "\nSome files are missing; run without --verify.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
