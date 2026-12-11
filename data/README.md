# Data

We use the **Grocery and Gourmet Food** category of **Amazon Reviews 2023** (McAuley Lab, UC San Diego).

- Website: <https://amazon-reviews-2023.github.io/>
- Hugging Face: <https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023>

## Download

You need Python 3.8 or newer. No extra packages are needed. From the repository root, run:

```bash
python data/download_data.py
```

The script puts the files in `data/raw/`. That folder is in `.gitignore`, so **data never goes into Git**.

| File | What it is | Size |
| ---- | ---------- | ---- |
| `Grocery_and_Gourmet_Food.5core.csv` | 5-core ratings: every user and every item has at least 5 ratings. Columns: `user_id, parent_asin, rating, timestamp` (timestamp in ms). About 404.8K users, 132.9K items and 3.9M ratings. | 229 MB |
| `meta_Grocery_and_Gourmet_Food.jsonl` | Item metadata, one JSON object per line: `title`, `description`, `features`, `categories`, `price`, `store`, `images`, `details`, `parent_asin`, ... | 1.4 GB |

Join the two files on `parent_asin`.

How the script makes sure everyone gets the same files:

- The files come from one fixed Hugging Face revision (`2b6d039`). If the dataset changes later, we still get the old files.
- Each file is checked against a fixed SHA-256 hash. If the check fails, the file is deleted and the script stops with an error.
- If a download stops halfway, run the script again and it continues where it stopped.
- `python data/download_data.py --verify` only checks the files you already have. `--force` downloads everything again.

You need about 1.6 GB of free disk space.

## Train, validation and test split (NBD-41)

For each user, ratings are sorted by time (ties by item id). The oldest ratings go to train, the next ~10% to validation and the newest ~10% to test. Users with 3 or more ratings always get at least 1 rating in validation and 1 in test, so overall the split is about **74.6% train, 12.7% validation and 12.7% test** (438,943 / 74,881 / 74,881 ratings). Users with fewer than 3 ratings stay entirely in train. Every validation and test user therefore also has train ratings, and for each user the test ratings are newer than their train ratings. Models must only use `ratings_train` for fitting. No cold-start user group is held out for now. About 10,950 items in validation or test never appear in train. Files: `data/clean/ratings_train`, `ratings_val`, `ratings_test` (Parquet, not committed to Git).

## Licence and terms

- **The dataset pages give no explicit licence or terms of use.** The website only says "Copyright © 2024, McAuley Lab". The Hugging Face card has no licence field.
- The paper that describes the dataset ([arXiv:2403.03952](https://arxiv.org/abs/2403.03952)) is licensed CC BY 4.0. That licence covers the paper, not necessarily the data.
- The reviews and metadata come from Amazon. Amazon and the original reviewers keep their rights.
- **Our rules:** use the data only for this non-commercial college project. Do not share the files again (send people this script instead). Do not show personal reviewer details in the app or the report. Cite the authors in the report.

### Citation (use this in the report)

```bibtex
@article{hou2024bridging,
  title={Bridging Language and Items for Retrieval and Recommendation},
  author={Hou, Yupeng and Li, Jiacheng and He, Zhankui and Yan, An and Chen, Xiusi and McAuley, Julian},
  journal={arXiv preprint arXiv:2403.03952},
  year={2024}
}
```


## Clean sample (NBD-40)

Random 15% of users, **seed 42**: **60,714 users, 108,733 items, 588,705 ratings**.

- Rows with a missing user, item or rating, and duplicate ratings, were removed (none were found; if a user rated an item twice, the latest rating is kept).
- 13 items without a title were removed, together with their ratings, because the T3 spec says the title cannot be empty.
- Users and items were renumbered from 1. The old ids are in `user_id_map` and `item_id_map`.
- Item details (title, category, price, brand, description) were joined to the items table. Missing values are left empty.
- Users have no real age group, gender or city, so those columns are empty and `is_synthetic` is False.
- Output files are in `data/clean` (`users`, `items`, `ratings` and the two id maps, as Parquet). They are not committed to Git.

## Shared copy on the project server

The raw files and all the clean files (including the train, validation and test split) are on the project server at `/srv/rec-cloud/data`. Copy them instead of rebuilding them yourself:

```bash
mkdir -p data/clean
scp 'ubuntu@16.170.130.161:/srv/rec-cloud/data/clean/*' data/clean/
```

You need server access first. See "Project data on the server" in [`docs/server.md`](../docs/server.md).

## Fake demographics (NBD-42)

The Amazon data has no age, gender or city, but the demographic model needs them. `data/generate_demographics.py` creates **artificial** values for every dataset user:

```bash
python data/generate_demographics.py
```

- It reads `data/clean/users.parquet` and writes `data/clean/users_demographics.parquet` with the columns `user_id, age_group, gender, city, is_synthetic` (as in the T3 spec).
- Age groups are `18-24`, `25-34`, `35-44` and `45+`. Genders are `female`, `male` and `other`. Cities come from a short list at the top of the script.
- Every row has `is_synthetic = True`. Real users who sign up in the app give real values and are stored with `is_synthetic = False`.
- The seed is fixed (`--seed 42`). A user's values depend only on the seed and the `user_id`, so the output is the same every time you run it.

> **Note for the report:** these values are artificial. Results of the demographic model therefore show how the method works, not real-world behaviour.
