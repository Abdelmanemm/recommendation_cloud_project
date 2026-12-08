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
