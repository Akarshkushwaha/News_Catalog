"""Collect older Indian news articles from newspaper sitemaps, labelled by the section in the article's address.

    .venv\\Scripts\\python src\\collect_archive.py              # up to 200 new articles per section per site
    .venv\\Scripts\\python src\\collect_archive.py --cap 100    # fewer
    .venv\\Scripts\\python src\\collect_archive.py --months 6   # look back 6 months instead of 12

RSS feeds (src/collect_indian.py) only list today's stories. Sitemaps list every article a site published, by
day or month, so they reach back much further. The section in the address gives the label, exactly as the RSS
section does: hindustantimes.com/lifestyle/health/... is Health, indianexpress.com/article/sports/... is Sports.
Mixed sections ('india-news', 'news/national', opinion) are skipped, as are live blogs, photos and videos.

Articles are picked at random from many dates, so one big story does not fill a section, and each section is
capped per site to keep the classes balanced. Output is appended to data/raw/indian_news.csv (the same file and
columns as collect_indian.py); addresses already there are skipped. Progress is saved every SAVE_EVERY articles.
Requests to each site are spaced DELAY seconds apart. Keep the data for study; do not redistribute it.
"""
import argparse
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_indian import DELAY, MIN_WORDS, OUT, UA, body_from_soup, clean  # noqa: E402

SAVE_EVERY = 200
OTHER_CAP_SHARE = 0.6   # 'Other' already has the most articles, so it gets a smaller cap
SKIP = re.compile(r"/(photos?|videos?|web-stories|live-updates?|liveblog|opinion|podcast|gallery|visual-stories)/|live-updates|-live-",
                  re.I)

# path prefix (after the domain) -> label; the first match wins
RULES = {
    "Hindustan Times": [
        ("cricket/", "Sports"), ("sports/", "Sports"), ("business/", "Business"), ("technology/", "Technology"),
        ("entertainment/", "Entertainment"), ("htcity/cinema/", "Entertainment"), ("lifestyle/health/", "Health"),
        ("education/", "Education"), ("cities/", "Other"), ("world-news/", "Other"),
    ],
    "Indian Express": [
        ("article/sports/", "Sports"), ("article/business/", "Business"), ("article/technology/", "Technology"),
        ("article/entertainment/", "Entertainment"), ("article/lifestyle/health", "Health"),
        ("article/health-wellness/", "Health"), ("article/education/", "Education"),
        ("article/political-pulse/", "Politics"), ("article/cities/", "Other"), ("article/world/", "Other"),
    ],
    "The Hindu": [
        ("sport/", "Sports"), ("business/", "Business"), ("sci-tech/health/", "Health"),
        ("sci-tech/technology/", "Technology"), ("sci-tech/science/", "Technology"), ("entertainment/", "Entertainment"),
        ("education/", "Education"), ("elections/", "Politics"), ("news/cities/", "Other"), ("news/international/", "Other"),
    ],
    "Times of India": [
        ("sports/", "Sports"), ("business/", "Business"), ("entertainment/", "Entertainment"),
        ("life-style/health-fitness/", "Health"), ("city/", "Other"), ("world/", "Other"),
    ],
}
DOMAIN = {"Hindustan Times": "https://www.hindustantimes.com/", "Indian Express": "https://indianexpress.com/",
          "The Hindu": "https://www.thehindu.com/", "Times of India": "https://timesofindia.indiatimes.com/"}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]


def _locs(session, url):
    time.sleep(DELAY)
    r = session.get(url, timeout=60)
    r.raise_for_status()
    return re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", r.text)


def _months_back(n):
    d = date.today().replace(day=1)
    out = []
    for _ in range(n):
        out.append(d)
        d = (d - timedelta(days=1)).replace(day=1)
    return out


def _days_back(n_days, k, rng):
    today = date.today()
    return [today - timedelta(days=x) for x in sorted(rng.sample(range(2, n_days), min(k, n_days - 2)))]


def sitemaps(site, months, rng):
    """Sitemap addresses to read for a site, spread over the last `months` months."""
    if site == "Hindustan Times":
        return [f"https://www.hindustantimes.com/sitemap/{MONTHS[d.month - 1]}-{d.year}.xml" for d in _months_back(months)]
    if site == "Times of India":
        return [f"https://timesofindia.indiatimes.com/staticsitemap/toi/category/{c}/{d.year}-{MONTHS[d.month - 1].title()}-1.xml"
                for c in ("sports", "business", "entertainment", "life-style", "city", "world") for d in _months_back(months)]
    if site == "Indian Express":
        return [f"https://indianexpress.com/sitemap.xml?yyyy={d.year}&mm={d.month:02d}&dd={d.day:02d}"
                for d in _days_back(months * 30, months * 8, rng)]
    if site == "The Hindu":
        return [f"https://www.thehindu.com/sitemap/archive/all/{d:%Y%m%d}_1.xml" for d in _days_back(months * 30, months * 12, rng)]
    raise ValueError(site)


def label_for(site, url):
    if SKIP.search(url) or not url.startswith(DOMAIN[site]):
        return None
    path = url[len(DOMAIN[site]):]
    for prefix, label in RULES[site]:
        if path.startswith(prefix):
            return label
    return None


def title_from_soup(soup):
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "")
        except Exception:
            continue
        for d in (data if isinstance(data, list) else [data]):
            if isinstance(d, dict) and d.get("headline"):
                return str(d["headline"])
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return og["content"]
    h1 = soup.find("h1")
    return h1.get_text(" ", strip=True) if h1 else ""


class Store:
    """Collected rows shared by the site threads; saves to disk every SAVE_EVERY new rows."""

    def __init__(self, old):
        self.old, self.rows, self.lock, self.saved = old, [], threading.Lock(), 0

    def add(self, row):
        with self.lock:
            self.rows.append(row)
            if len(self.rows) - self.saved >= SAVE_EVERY:
                self.save()

    def save(self):
        df = pd.concat([self.old, pd.DataFrame(self.rows)], ignore_index=True)
        df["_k"] = df["text"].str.lower().str.slice(0, 200)
        df = df.drop_duplicates("url").drop_duplicates("_k").drop(columns="_k").reset_index(drop=True)
        df.to_csv(OUT, index=False)
        self.saved = len(self.rows)
        return df


def collect_site(site, months, cap, seen, store, seed):
    rng = random.Random(seed)
    s = requests.Session()
    s.headers["User-Agent"] = UA
    candidates = {}
    for sm in sitemaps(site, months, rng):
        try:
            for u in _locs(s, sm):
                lab = label_for(site, u)
                if lab and u not in seen:
                    candidates.setdefault(lab, set()).add(u)
        except Exception as e:
            print(f"  {site}: skip sitemap {sm} ({e.__class__.__name__})", flush=True)
    print(f"  {site}: candidates " + ", ".join(f"{k} {len(v)}" for k, v in sorted(candidates.items())), flush=True)

    got = {}
    for lab, urls in sorted(candidates.items()):
        limit = int(cap * OTHER_CAP_SHARE) if lab == "Other" else cap
        urls = sorted(urls)
        rng.shuffle(urls)
        for u in urls:
            if got.get(lab, 0) >= limit:
                break
            time.sleep(DELAY)
            try:
                r = s.get(u, timeout=20)
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "html.parser")
                body, title = clean(body_from_soup(soup)), clean(title_from_soup(soup))
            except Exception:
                continue
            if len(body.split()) < MIN_WORDS or not title:
                continue
            seen.add(u)
            store.add({"title": title, "text": body, "label": lab, "source": site, "url": u})
            got[lab] = got.get(lab, 0) + 1
        print(f"  {site:16s} {lab:13s} +{got.get(lab, 0):4d}", flush=True)
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=int, default=200, help="most new articles per section per site")
    ap.add_argument("--months", type=int, default=12, help="how far back to look")
    ap.add_argument("--sites", nargs="*", default=list(RULES), help="sites to use")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    old = pd.read_csv(OUT) if os.path.exists(OUT) else pd.DataFrame(columns=["title", "text", "label", "source", "url"])
    seen = set(old["url"])
    store = Store(old)
    print(f"{len(old)} articles already collected; reading sitemaps of {len(args.sites)} sites...", flush=True)
    with ThreadPoolExecutor(max_workers=len(args.sites)) as ex:  # one thread per site keeps each site's pace gentle
        list(ex.map(lambda site: collect_site(site, args.months, args.cap, seen, store, args.seed), args.sites))
    df = store.save()
    print(f"\nAdded {len(df) - len(old)} new articles; total {len(df)} saved to {os.path.relpath(OUT)}", flush=True)
    print(df["label"].value_counts().to_string(), flush=True)


if __name__ == "__main__":
    main()
