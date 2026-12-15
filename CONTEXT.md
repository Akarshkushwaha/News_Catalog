# News Catalog: Project Context

One-file summary of the whole project: what it does, the data, the models, the results, how to run it, and what is still open. Written for a new reader (a teammate, a supervisor or an examiner).

## 1. What the project is

**News Catalog Using NLP** classifies an English news article into one of eight categories and stores it in a searchable catalog.

- **Categories:** Politics, Sports, Technology, Business, Education, Entertainment, Health, Other.
- **Output per article:** the category, a confidence score and the words that drove the decision. Below 50% confidence the article is marked **Uncertain** instead of being guessed.
- **Interface:** a Gradio web app. It classifies a pasted article, an uploaded file (CSV, TXT, a newspaper PDF or a photo of a page; a page is split into its articles, scans and photos are read with OCR) and lets you browse and search the stored catalog (SQLite).
- **Goal added later:** classify **Indian** news well, because the original data is mostly non-Indian.

**Team (B.Tech CSE, Batch 2023-27, MJPRU Bareilly):** Divyanshu Rajput (240089020054), Akarsh Kushwaha (240089020045), Manish Kumar (240089020064), Divyanshu Tiwari (240089020055). **Supervisor:** Dr. Brajesh Kumar.

## 2. Folder map

```
app.py                   Gradio web app
src/newscatalog.py       preprocessing, predict(), catalog (SQLite) functions
src/page_reader.py       reads newspaper PDFs and photos (OCR), splits a page into articles
src/train.py             trains and saves the deployed model, can rebuild the catalog
src/collect_indian.py    collects Indian articles from newspaper RSS feeds
src/collect_archive.py   collects older Indian articles from newspaper sitemaps
src/prepare_abp.py       cleans the user's English_*_shc_ldc_lpc.csv files
src/prepare_inshorts.py  prepares the Inshorts dataset
src/prepare_toi.py       Times of India headlines + Indian financial news
src/fix_labels.py        two-opinion label rectification
notebooks/               01 data/EDA/cleaning, 02 classical models, 03 neural models, 04 catalog
models/                  best_classical.joblib (deployed), nb_scratch.joblib, best_neural_TextCNN_800.keras
results/                 metrics CSVs and figures/
catalog/news.db          SQLite catalog (not in the repository, ~150 MB)
dissertation/            report sources, build.py (PDF), make_docx.py (Word), make_figures.py
demo/                    sample uploads: demo_upload.csv and a sample newspaper page as PDF, scan and photo
```

## 3. Data

### 3.1 Original data
| Data | Use | Size |
|---|---|---|
| **MN-DS** (Petukhova & Fachada, 2023, CC-BY 4.0) | Labelled training data, 17 IPTC topics mapped to 8 classes | 10,917 raw, 5,689 after cleaning and balancing |
| `news_article.csv` | Unlabelled; only fills the catalog, never used for training | 23,544 raw, 16,462 clean |

### 3.2 Indian data (added to fix the domain shift)
| Source | What it is | Used in the saved model |
|---|---|---|
| **RSS articles** (`collect_indian.py`) | Full articles from The Hindu, Indian Express, Hindustan Times, Mint, News18, Times of India; label = newspaper section. 4,903 collected. | Yes, weight 1.0. A hash of the URL holds out 1,227 articles as the **Indian test set**. |
| **ABP-style CSVs** (user's files) | Indian news with noisy labels; cleaned, then labels rectified | Yes, weight 0.3 |
| **Indian Financial News** (Hugging Face, `kdave`) | 4,000 Business articles | Yes, weight 0.3 |
| **Inshorts** (Hugging Face, `shivam9980`) | 35,009 short items | Tried, weight 0 |
| **Times of India headlines** (Harvard Dataverse, CC0) | 59,503 headlines | Tried, weight 0 |

The last two lowered accuracy, so they are prepared but switched off (`--w ins=0.1 toi=0.1` turns them on).

### 3.3 Label rectification (`fix_labels.py`)
Two independent opinions on each row: **A** is the saved model, **B** is a 5-fold cross-validated model trained on the same file.
- A and B agree, A at least 70% sure, label differs: **relabel**.
- A at least 50% sure but B disagrees: **drop** the row.
- Otherwise keep the label.
- Every change is logged in `results/label_fixes.csv` for a manual check.

Result: the ABP train file had 271 rows relabelled and 4,215 dropped; Inshorts had 739 relabelled and 9,025 dropped. The ABP's vague labels (World, India, Lifestyle, Auto) were added as **Other** only where the model was at least 70% sure (3,475 rows).

## 4. Notebooks, one line each

1. **`01_data_eda_cleaning`** loads and audits the data, maps labels, cleans noise (URLs, HTML, bylines, boilerplate), removes duplicates and near-duplicates (cosine > 0.9), explores the data, tests for source and length shortcuts, flags 191 suspicious labels, balances **Other** to 1,500 and splits 70/15/15.
2. **`02_classical_models`** preprocesses text, writes Naive Bayes from scratch (verified identical to scikit-learn), tunes Logistic Regression and Linear SVM on the validation set, tests once, saves the best model and builds `predict()`.
3. **`03_neural_models`** trains TextCNN and BiLSTM from scratch at several input lengths and compares them with the classical models.
4. **`04_catalog`** builds the SQLite catalog and the search functions.

## 5. Model

- **Features:** TF-IDF on 1-2 word n-grams, up to 50,000 features, sub-linear term frequency. The headline is repeated **4 times** (`TITLE_WEIGHT=4`) before the body, because the headline carries most of the topic.
- **Classifier:** Linear SVM (C = 3, class weights balanced) inside `CalibratedClassifierCV` (5-fold) so it outputs probabilities. Trained with per-source sample weights.
- **Uncertain threshold:** 0.5.
- **Saved model:** trained on 28,532 articles (`--w toi=0 ins=0 abp=0.3 fin=0.3`). Older models are backed up in `models/`.
- **Retrained 15 Dec 2026 (current app model):** 15,316 articles: MN-DS, 8,784 Indian articles from RSS feeds and sitemaps (`collect_archive.py`; 2,166 held out) and financial news; no ABP data. Indian test 88.1% (previous model 83.6% on the same set), MN-DS 81.4%. The report's numbers are for the 8 Dec model.
- **Save rule in `train.py`:** the model is saved only if Indian accuracy improves and MN-DS accuracy drops by at most 3 points.

## 6. How accuracy is measured

Accuracy = correct predictions / test articles, on articles the model never trained on.

- **MN-DS split:** 3,982 train / 853 validation / 854 test. Validation is for tuning, the test set is used once at the end.
- **Duplicates were removed before splitting**, so a copy of a test article cannot sit in the training data.
- **Indian test set:** 1,227 real articles held out by URL hash. Labels come from the newspaper section and are never rectified, so it is a fair judge of the Indian data.
- **Other measures:** per-class precision, recall and F1; macro-F1 (each class counts equally); confusion matrices; 5-fold cross-validation for model choices; accuracy above the confidence threshold.

## 7. Results

### MN-DS test set (854 articles)
| Model | Accuracy | Macro-F1 |
|---|---|---|
| Linear SVM, headline x4, train+val (app model, earlier version) | 85.2% | 0.857 |
| Linear SVM (notebook 2) | 83.3% | 0.833 |
| Logistic Regression | 81.3% | 0.816 |
| TextCNN (800 tokens) | 80.7% | 0.810 |
| BiLSTM (400 tokens) | 74.0% | 0.739 |
| Naive Bayes (from scratch) | 73.4% | 0.739 |

The **deployed** model (with the Indian data added) scores **83.4%** on the MN-DS test set. That is about 1.8 points below the earlier app model, the price of adapting to Indian news.

### Indian test set (1,227 articles)
- Accuracy rose from **78.3% to 88.1%** after adding the Indian data.
- Per-class F1: Sports .989, Entertainment .955, Education .914, Business .887, Politics .869, Technology .819, Other .818, Health .811.

### Other findings
- Bias tests: a source-only or length-only model does no better than always guessing the biggest class (0.58), so there is no shortcut.
- **Other** and **Politics** are the most confused pair.
- With the Uncertain label, accuracy on the confident 94% of MN-DS test articles is 87.7%.

## 8. Run it

```powershell
.venv\Scripts\python app.py                    # web app at http://127.0.0.1:7860
.venv\Scripts\python src\train.py --rebuild    # retrain and rebuild the catalog
```
If port 7860 is busy, stop the old process:
`Get-NetTCPConnection -LocalPort 7860 | % { Stop-Process -Id $_.OwningProcess -Force }`

Rebuild the report from `dissertation/`:
```powershell
..\.venv\Scripts\python build.py        # PDF
..\.venv\Scripts\python make_docx.py    # Word
```

## 9. Dissertation

- 71 pages, same format as the MJPRU sample: Computer Modern font, six chapters, bibliography.
- Every figure and table has a "Source:" line.
- Chapter 3.11 and 4.11 describe the Indian-news work.
- Built from HTML by `build.py` (Chrome headless to PDF) and by `make_docx.py` (Word).
- `make_figures.py` redraws the charts in the report font without touching data or models.

## 10. Known limitations and open items

- **The data is not in the repository** (GitHub's 100 MB limit; the articles belong to their publishers). `README.md` explains how to re-create it.
- **App screenshots** in Chapter 5 still show the older model. Retake them.
- **The HOD name and the date** on the certificate are blank.
- **The deployed model trades some MN-DS accuracy for Indian accuracy** (83.4% against 85.2%; the 15 Dec model 81.4%).
- **National, court and state news** (sections too mixed to label from the address) is missing from the training data, so on a full e-paper many such stories come out Uncertain. Hand-labelled examples would fix this.
- **Re-running notebook 2** gives Linear SVM 0.831 against the reported 0.833, so a few chart titles differ from the table by about 0.001.
- Health and Technology are the weakest Indian classes (F1 about 0.81-0.82).
- **Future work:** a pre-trained transformer (BERT), more Indian labelled data, Hindi news.
