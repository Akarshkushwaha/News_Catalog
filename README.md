# News Catalog Using NLP

Classifies English news articles into **Politics, Sports, Technology, Business, Education, Entertainment, Health or Other**, explains each decision, and stores the articles in a searchable catalog. The model is tuned to work well on **Indian** news as well as on the international MN-DS dataset.

For a full project summary (data, methods, results, open items) see [CONTEXT.md](CONTEXT.md).

## What it does
- Gives each article a category, a confidence score and the words that drove the decision.
- Below 50% confidence the article is marked **Uncertain** instead of being guessed.
- Web app (Gradio) with three uses: classify a pasted article, classify an uploaded file, and browse or search the catalog (SQLite).
- Uploads can be `.txt`, `.csv`, a **newspaper PDF** or a **photo of a newspaper page**. A page is split into its separate articles and each one is classified (see [Newspaper PDFs and photos](#newspaper-pdfs-and-photos)).

## Architecture
A full illustrated guide to the system, written in simple language, is in [docs/Architecture_Explained.pdf](docs/Architecture_Explained.pdf) (23 pages). It covers the data, cleaning, TF-IDF, the Linear SVM, how accuracy is measured, the models we tried and dropped, and the app. A few of its diagrams are below.

### The whole system
The project has two halves: the model is built once from labelled articles (top), then the web app loads the saved model and uses it on whatever the user gives it (bottom). Both halves run the same pre-processing code.

![System architecture](docs/architecture/01_architecture.png)

### Data and cleaning
| Where the data comes from | How MN-DS is cleaned |
|---|---|
| ![Data sources](docs/architecture/02_data_sources.png) | ![Cleaning funnel](docs/architecture/03_cleaning_funnel.png) |

The 5,689 cleaned MN-DS articles are split 70 / 15 / 15. The test set is used once, at the end:

![Train, validation and test split](docs/architecture/04_split.png)

### From text to numbers
Pre-processing on a real headline (actual output of `preprocess()`), and a small worked TF-IDF example:

| Pre-processing | TF-IDF |
|---|---|
| ![Pre-processing](docs/architecture/05_preprocessing.png) | ![TF-IDF example](docs/architecture/06_tfidf_example.png) |

### The model
A Linear SVM finds the dividing line with the widest margin between categories. With 8 categories it trains one line per category (one-vs-rest), and calibration turns the scores into probabilities. Below 50% the answer is Uncertain.

| Linear SVM | One-vs-rest on a real article |
|---|---|
| ![Linear SVM margin](docs/architecture/07_linear_svm.png) | ![One-vs-rest probabilities](docs/architecture/08_one_vs_rest.png) |

### Results
Six models were compared on the same 854 MN-DS test articles. Linear SVM was the most accurate and also one of the fastest to train.

| Model comparison | Confusion matrix of the final model |
|---|---|
| ![Model comparison](docs/architecture/10_model_comparison.png) | ![Confusion matrix](docs/architecture/09_confusion_matrix.png) |

The confusion matrix is from a re-run of the final model (84.7%; the reported run scored 85.2%, the difference coming from random folds inside calibration). Adding Indian data:

![Indian adaptation](docs/architecture/12_indian_adaptation.png)

### Reading a newspaper page
![Newspaper PDF and photo reader](docs/architecture/11_newspaper_reader.png)

## Folder structure
```
app.py                   Gradio web app
src/newscatalog.py       preprocessing, predict(), catalog (SQLite) functions
src/page_reader.py       reads newspaper PDFs and photos (OCR) and splits a page into articles
src/train.py             trains and saves the app model; --rebuild re-classifies the catalog
src/collect_indian.py    collects Indian articles from newspaper RSS feeds
src/collect_archive.py   collects older Indian articles from newspaper sitemaps
src/prepare_abp.py       cleans the English_*_shc_ldc_lpc.csv files (Indian news)
src/prepare_inshorts.py  prepares the Inshorts dataset (Indian news)
src/prepare_toi.py       prepares Times of India headlines and Indian financial news
src/fix_labels.py        corrects noisy labels in the Indian files
src/build_mnds.py        rebuilds the MN-DS train/val/test splits without the notebooks
collect_daily.bat        one collection run with a log, for a daily scheduled task
notebooks/               01 EDA & cleaning | 02 classical models | 03 neural models | 04 catalog
models/                  best_classical.joblib (app model), nb_scratch.joblib, best_neural_TextCNN_800.keras
results/                 metrics CSVs and figures/
dissertation/            report sources; build.py (PDF), make_docx.py (Word), make_figures.py (charts)
demo/                    sample uploads: demo_upload.csv, demo_newspaper.pdf / _scan.pdf / .png (make_demo_page.py)
docs/                    Architecture_Explained.pdf (illustrated guide) and architecture/ diagrams
data/                    datasets (not in the repository, see below)
catalog/news.db          SQLite catalog (not in the repository, see below)
```

## Setup
Python 3.11 or 3.12. Create a virtual environment and install the packages:
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```
`scikit-learn` is pinned to 1.9.1, the version the saved model was trained with.
The notebooks also need `wordcloud`, `seaborn`, `matplotlib`, `tensorflow` and `jupyter`. The NLTK WordNet data is downloaded automatically on first run.

## Run the web app
```powershell
.venv\Scripts\python app.py
```
Then open http://127.0.0.1:7860. The trained model is included, so the app works without any data; the catalog starts empty until it is rebuilt (see below).

To let other people open it, set one of these before running:
`$env:NEWSCATALOG_HOST='0.0.0.0'` (devices on the same network) or `$env:NEWSCATALOG_SHARE='1'` (temporary public link). `NEWSCATALOG_PORT` changes the port.

If port 7860 is busy, stop the old process:
`Get-NetTCPConnection -LocalPort 7860 | % { Stop-Process -Id $_.OwningProcess -Force }`

## Newspaper PDFs and photos
The Upload tab accepts a newspaper PDF or a photo of a page (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tif`).

1. **Reading the text.** A PDF's own text is read directly. A scanned PDF page (no text layer) and a photo are read with OCR ([RapidOCR](https://github.com/RapidAI/RapidOCR), runs locally, no separate install). OCR output is repaired: missing spaces between words are restored and a tilted photo is straightened.
2. **Finding the articles.** Lines set in much larger type than the body text are taken as headlines. Each body line is given to the nearest headline above it that covers it horizontally, and columns are read left to right. Pieces under 40 words (mastheads, captions, adverts) are skipped.
3. **Classifying.** Each article is classified like any other, and the results table lists its headline, section and confidence.

Choose **One article** instead when the file holds a single story; a whole front page read as one article mixes topics and usually comes out Uncertain.

Try it with the files in `demo/`: `demo_newspaper.pdf` (text PDF), `demo_newspaper_scan.pdf` (scan) and `demo_newspaper.png` (photo). All three give the same five articles, each in the right section.

**Limits:** an article continued on another page is read as two pieces; a blurred, dark or strongly angled photo reads poorly; only English text is supported.

## The model
- **Features:** TF-IDF on single words and word pairs (up to 50,000 features, sub-linear term frequency). The headline is repeated 4 times before the body, because the headline carries most of the topic.
- **Classifier:** Linear SVM (C = 3, balanced class weights), calibrated with 5-fold `CalibratedClassifierCV` so it outputs probabilities.
- **Training data:** 15,316 articles: MN-DS train + val (4,835), 6,618 Indian newspaper articles and 3,863 Indian financial news articles, each source weighted by how reliable its labels are (see [Indian news](#indian-news)).

## Results

### Current app model (retrained 15 December 2026)
Trained by `src/train.py` on MN-DS, 8,784 Indian articles collected from RSS feeds and sitemaps (2,166 held out for testing) and Indian financial news.

| Test set | Previous app model | Current app model |
|---|---|---|
| Indian test set (2,166 articles) | 83.6% | **88.1%** |
| MN-DS test set (854 articles) | 83.1% | **81.4%** (macro-F1 0.811) |

Per-class F1 on the Indian test set: Sports 0.980, Entertainment 0.941, Education 0.912, Business 0.897, Health 0.878, Politics 0.868, Technology 0.832, Other 0.741.

The Indian test set is articles from clearly labelled newspaper sections, like the training data, so it flatters the model. On a full e-paper, court, state and national stories (sections too mixed to label automatically) are often marked Uncertain.

The numbers below are the ones reported in the dissertation, for the model trained on 8 December 2026 (28,532 articles, including the team's ABP-style files). That Indian test set (1,227 articles) is different from the one above, so the two Indian scores cannot be compared.

### Dissertation model: MN-DS test set (854 articles)
| Model | Accuracy | Macro-F1 |
|---|---|---|
| **Linear SVM + Indian data (app model until 15 Dec)** | **83.4%** | **0.833** |
| Linear SVM, headline x4, MN-DS only (earlier app model) | 85.2% | 0.857 |
| Linear SVM (TF-IDF, notebook 2) | 83.3% | 0.833 |
| Logistic Regression | 81.3% | 0.816 |
| TextCNN (800 tokens) | 80.7% | 0.810 |
| BiLSTM (400 tokens) | 74.0% | 0.739 |
| Naive Bayes (from scratch) | 73.4% | 0.739 |

### Dissertation model: Indian test set (1,227 articles)
Real newspaper articles held out from training. Their labels come from the newspaper section and are never corrected.

| Model | Accuracy |
|---|---|
| Earlier app model (MN-DS only) | 78.3% |
| **App model until 15 Dec (with Indian data)** | **88.1%** |

Per-class F1 on the Indian test set: Sports 0.989, Entertainment 0.955, Education 0.914, Business 0.887, Politics 0.869, Technology 0.819, Other 0.818, Health 0.811.

Adding Indian data raised Indian accuracy by about 10 points and cost about 1.8 points on MN-DS.

### How accuracy is measured
- MN-DS is split 70/15/15 (3,982 train, 853 validation, 854 test) **after** duplicates and near-duplicates are removed, so no copy of a test article is in the training data. Validation is used for tuning; the test set is used once, at the end.
- The Indian test set is chosen by a hash of each article's URL, so it stays the same on every run.
- With the Uncertain label, accuracy on the confident 94% of MN-DS test articles is 87.7%.
- Bias checks: a model that sees only the source or only the article length does no better than always guessing the largest class.

## Indian news
The MN-DS data is mostly British and American, so the first model did poorly on Indian news. Indian data was added from these sources:

| Source | Script | Weight in the app model |
|---|---|---|
| Newspaper RSS articles (The Hindu, Indian Express, Hindustan Times, Mint, News18, Times of India), labelled by section | `collect_indian.py` | 1.0 (a quarter held out as the Indian test set) |
| Older articles from newspaper sitemaps (Hindustan Times, Indian Express, The Hindu, Times of India), labelled by the section in the address | `collect_archive.py` | 1.0 (same file and test split as RSS) |
| `English_*_shc_ldc_lpc.csv` files (Indian news, noisy labels) | `prepare_abp.py`, then `fix_labels.py` | 0.3 |
| Indian Financial News (Hugging Face `kdave/Indian_Financial_News`) | `prepare_toi.py` | 0.3 |
| Inshorts (Hugging Face `shivam9980/Inshorts-english`) | `prepare_inshorts.py`, then `fix_labels.py` | 0 (tried; lowered accuracy) |
| Times of India headlines (Harvard Dataverse, CC0) | `prepare_toi.py` | 0 (tried; lowered accuracy) |

`fix_labels.py` corrects noisy labels using two independent opinions: the saved model, and a cross-validated model trained on the same file. A label is changed only when both agree and the saved model is at least 70% sure. Rows where they disagree are dropped. Every change is logged in `results/label_fixes.csv`.

## Retrain the app model
```powershell
.venv\Scripts\python src\train.py                       # train, evaluate, save only if better
.venv\Scripts\python src\train.py --rebuild             # same, then re-classify every catalog article
.venv\Scripts\python src\train.py --w ins=0.1 toi=0.1   # change source weights (0 = not used)
.venv\Scripts\python src\train.py --force               # save even if not better
```
A new model is saved only if it is more accurate on the Indian test set **and** loses at most 3 points on the MN-DS test set. The previous model is backed up next to it in `models/`.

## Data is not in this repository
The `data/` folder, the 150 MB catalog database and the `English_*_shc_ldc_lpc.csv` files are left out (GitHub's 100 MB file limit, and the articles belong to their publishers). Re-create them:

1. **MN-DS:** put `mnds_train.jsonl` (Petukhova & Fachada, 2023, CC-BY 4.0, DOI 10.5281/zenodo.7394850, Hugging Face mirror `textminr/mn-ds`) and `news_article.csv` in `data/raw/`. Run the notebooks in order; they write `data/processed/`.
   To get only the training splits, without `news_article.csv` (it just fills the catalog), run `.venv\Scripts\python src\build_mnds.py`. It repeats notebook 1's MN-DS steps and gives the same 3,982 / 853 / 854 split.
2. **Indian news** (optional but needed for the Indian results):
   - `.venv\Scripts\python src\collect_indian.py` collects RSS articles into `data/raw/indian_news.csv`. A feed only lists its latest stories, so run it on many days to grow the set; `collect_daily.bat` does one run and logs it to `data/raw/collect_log.txt`, ready for Windows Task Scheduler.
   - `.venv\Scripts\python src\collect_archive.py` adds older articles from the newspapers' sitemaps (up to 200 per section per site, from the last 12 months; about an hour).
   - Download the Indian financial news and Times of India headline datasets into `data/raw/` (see the top of `src/prepare_toi.py`), then run `src\prepare_toi.py`.
   - Put the `English_*_shc_ldc_lpc.csv` files in the project folder and run `src\prepare_abp.py`.
   - Optional: download Inshorts (see `src/prepare_inshorts.py`) and run it.
   - Run `src\fix_labels.py` to correct the labels of the ABP and Inshorts files.
3. `.venv\Scripts\python src\train.py --rebuild` trains the model and fills the catalog.

## Re-run a notebook
```powershell
.venv\Scripts\python -m jupyter nbconvert --to notebook --execute --inplace notebooks\04_catalog.ipynb
```

## Build the dissertation
```powershell
cd dissertation
..\.venv\Scripts\python build.py        # PDF (uses headless Chrome)
..\.venv\Scripts\python make_docx.py    # Word
```
`make_figures.py` redraws the report's charts in the report font without touching data or models.

## Team
B.Tech CSE, Batch 2023-27, MJPRU Bareilly: Divyanshu Rajput, Akarsh Kushwaha, Manish Kumar, Divyanshu Tiwari. Supervisor: Dr. Brajesh Kumar.
