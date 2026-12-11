#!/usr/bin/env python3
"""Generate fake demographics for the dataset users (NBD-42, D4).

The Amazon data has no age, gender or city, but the demographic model needs
them. This script gives every dataset user an age group, a gender and a city.
**All values are artificial.** Every row is flagged ``is_synthetic = True``.

The values are reproducible: a user's row depends only on ``(seed, user_id)``,
so the same user always gets the same values, even if the order of the users
changes or users are added later.

Input:  data/clean/users.parquet           (column ``user_id``, from NBD-40)
Output: data/clean/users_demographics.parquet
        columns follow the T3 spec: user_id, age_group, gender, city, is_synthetic

Usage (from the repository root):

    python data/generate_demographics.py
    python data/generate_demographics.py --seed 42 --users data/clean/users.parquet

Needs: pandas and pyarrow (see requirements-data.txt).
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import pandas as pd

DEFAULT_SEED = 42
DEFAULT_USERS = Path("data/clean/users.parquet")
DEFAULT_OUT = Path("data/clean/users_demographics.parquet")

AGE_GROUPS = ["18-24", "25-34", "35-44", "45+"]
AGE_WEIGHTS = [0.25, 0.35, 0.22, 0.18]

GENDERS = ["female", "male", "other"]
GENDER_WEIGHTS = [0.48, 0.48, 0.04]

CITIES = [
    "Cairo", "Alexandria", "Giza", "Ismailia", "Mansoura",
    "Tanta", "Port Said", "Suez", "Assiut", "Luxor",
]
CITY_WEIGHTS = [0.30, 0.15, 0.15, 0.05, 0.07, 0.06, 0.05, 0.04, 0.07, 0.06]

COLUMNS = ["user_id", "age_group", "gender", "city", "is_synthetic"]


def make_demographics(user_ids, seed: int = DEFAULT_SEED) -> pd.DataFrame:
    """Return one synthetic demographic row per unique user id."""
    ids = pd.Series(list(user_ids)).drop_duplicates().reset_index(drop=True)
    rows = []
    for uid in ids:
        rng = random.Random(f"{seed}:{uid}")
        rows.append(
            (
                uid,
                rng.choices(AGE_GROUPS, AGE_WEIGHTS)[0],
                rng.choices(GENDERS, GENDER_WEIGHTS)[0],
                rng.choices(CITIES, CITY_WEIGHTS)[0],
                True,
            )
        )
    return pd.DataFrame(rows, columns=COLUMNS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--users", type=Path, default=DEFAULT_USERS, help="users file with a user_id column")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="where to write the demographics")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed (default: 42)")
    args = parser.parse_args()

    if not args.users.exists():
        sys.exit(
            f"Cannot find {args.users}. Create the clean files first (NBD-40), "
            "or copy them from the project server (see data/README.md)."
        )
    users = pd.read_parquet(args.users, columns=["user_id"])

    demographics = make_demographics(users["user_id"], seed=args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    demographics.to_parquet(args.out, index=False)
    print(f"Wrote {len(demographics):,} synthetic demographic rows to {args.out} (seed={args.seed})")


if __name__ == "__main__":
    main()
