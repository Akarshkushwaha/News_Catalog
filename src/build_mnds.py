"""Rebuild the MN-DS train/val/test splits without running notebook 1.

    .venv\\Scripts\\python src\\build_mnds.py

Input:  data/raw/mnds_train.jsonl (MN-DS, Petukhova & Fachada 2023, CC-BY 4.0;
        download from huggingface.co/datasets/textminr/mn-ds, file train.jsonl)
Output: data/processed/train.csv, val.csv, test.csv

Repeats exactly the MN-DS steps of notebooks/01_data_eda_cleaning (label mapping, boilerplate removal,
cleaning, length and duplicate filters, 'Other' balancing, stratified 70/15/15 split with seed 42), so the
splits match the ones the reported results were measured on. Notebook 1 also needs news_article.csv, which
only fills the catalog and is not used for training; this script skips it.
"""
import html
import os
import re

import numpy as np
import pandas as pd
from ftfy import fix_text
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.neighbors import NearestNeighbors

SEED = 42
BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAW, PROC = os.path.join(BASE, "data", "raw"), os.path.join(BASE, "data", "processed")
CLASSES = ["Politics", "Sports", "Technology", "Business", "Education", "Entertainment", "Health", "Other"]
LABEL_MAP = {
    "politics": "Politics",
    "sport": "Sports",
    "science and technology": "Technology",
    "economy, business and finance": "Business",
    "education": "Education",
    "arts, culture, entertainment and media": "Entertainment",
    "health": "Health",
}
OTHER_CAP = 1500

URL_RE = re.compile(r"https?://\S+|www\.\S+|pic\.twitter\.com/\S+")
EMAIL_RE = re.compile(r"\S+@\S+\.\S+")
HANDLE_RE = re.compile(r"(?<!\w)@\w+")
TAG_RE = re.compile(r"<[^>]+>")
DATELINE_RE = re.compile(r"^\s*[A-Z][A-Z .,'-]{2,40}\((?:Reuters|AP|AFP|PA|Xinhua|TASS|Sputnik)\)\s*[-–—]\s*")
AGENCY_RE = re.compile(r"\((?:Reuters|AP|AFP|PA|Xinhua|TASS|Sputnik)\)\s*[-–—]?", re.I)
BYLINE_RE = re.compile(r"^\s*By\s+[A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){0,3}\s*[|,\-–—]", re.M)


def split_sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", t) if 25 <= len(s.strip()) <= 300]


def find_boilerplate(texts, min_docs=15):
    counts = {}
    for t in texts:
        for s in set(split_sentences(t)):
            counts[s] = counts.get(s, 0) + 1
    return {s for s, c in counts.items() if c >= min_docs}


def clean_text(t, boilerplate=frozenset()):
    if not isinstance(t, str):
        return ""
    t = fix_text(t)
    t = html.unescape(t)
    t = TAG_RE.sub(" ", t)
    t = URL_RE.sub(" ", t)
    t = EMAIL_RE.sub(" ", t)
    t = HANDLE_RE.sub(" ", t)
    t = DATELINE_RE.sub("", t)
    t = AGENCY_RE.sub(" ", t)
    t = BYLINE_RE.sub("", t)
    if boilerplate:
        t = " ".join(s for s in re.split(r"(?<=[.!?])\s+|\n+", t) if s.strip() not in boilerplate)
    return re.sub(r"\s+", " ", t).strip()


def filter_df(df, min_words=50):
    df = df[df["text"].str.strip() != ""]
    df = df[df["text"].str.split().str.len() >= min_words]
    df = df.drop_duplicates("text")
    X = TfidfVectorizer(max_features=30000, stop_words="english", sublinear_tf=True).fit_transform(df["text"])
    dist, idx = NearestNeighbors(n_neighbors=2, metric="cosine").fit(X).kneighbors(X)
    drop = set()
    for i, (d, j) in enumerate(zip(dist[:, 1], idx[:, 1])):
        if 1 - d > 0.9 and i not in drop and j not in drop:
            drop.add(max(i, j))
    return df.iloc[[i for i in range(len(df)) if i not in drop]].reset_index(drop=True)


def main():
    np.random.seed(SEED)
    os.makedirs(PROC, exist_ok=True)
    mnds = pd.read_json(os.path.join(RAW, "mnds_train.jsonl"), lines=True)
    print("MN-DS raw:", len(mnds))
    mnds["label"] = mnds["category_level_1"].map(LABEL_MAP).fillna("Other")
    bp = find_boilerplate(mnds["content"].fillna("").astype(str))
    mnds["title"] = mnds["title"].fillna("").map(clean_text)
    mnds["text"] = mnds["content"].map(lambda x: clean_text(x, bp))
    mnds = filter_df(mnds)
    print("after cleaning and de-duplication:", len(mnds))

    other = mnds[mnds["label"] == "Other"]
    other_s = other.groupby("category_level_1", group_keys=False).apply(
        lambda g: g.sample(min(len(g), OTHER_CAP // other["category_level_1"].nunique() + 1), random_state=SEED))
    other_s = other_s.sample(min(OTHER_CAP, len(other_s)), random_state=SEED)
    final = pd.concat([mnds[mnds["label"] != "Other"], other_s]).sample(frac=1, random_state=SEED).reset_index(drop=True)
    print("after balancing 'Other':", len(final))

    cols = ["id", "source", "date", "title", "text", "category_level_1", "category_level_2", "label"]
    train, temp = train_test_split(final[cols], test_size=0.30, stratify=final["label"], random_state=SEED)
    val, test = train_test_split(temp, test_size=0.50, stratify=temp["label"], random_state=SEED)
    for n, d in [("train", train), ("val", val), ("test", test)]:
        d.to_csv(os.path.join(PROC, f"{n}.csv"), index=False)
        print(f"{n:5s} {len(d):5d}", dict(d["label"].value_counts().reindex(CLASSES)))


if __name__ == "__main__":
    main()
