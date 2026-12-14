"""News Catalog web app (Gradio).

Run from the project folder:
    .venv\\Scripts\\python app.py
then open http://127.0.0.1:7860

Optional environment variables:
    NEWSCATALOG_HOST   default 127.0.0.1 (use 0.0.0.0 to allow other devices on your network)
    NEWSCATALOG_PORT   default 7860
    NEWSCATALOG_SHARE  set to 1 for a temporary public gradio.live link
"""
import html
import os
import sys

import gradio as gr
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import newscatalog as nc  # noqa: E402
import page_reader as pr  # noqa: E402

nc.load_model()

# One muted ink colour per section, like a newspaper's section markers.
SECTION_COLOR = {
    "Politics": "#8c2f39", "Sports": "#2f5d50", "Technology": "#2d4a7a", "Business": "#7a5c1e",
    "Education": "#5b4a7a", "Entertainment": "#9a4a2c", "Health": "#3c6e3c", "Other": "#5a5a5a",
    "Uncertain": "#a0711f",
}
SPLIT, WHOLE = "Newspaper page: find each article", "One article"


# ---------------------------------------------------------------- small HTML helpers

def _esc(s):
    return html.escape(str(s if s is not None else ""))


def _pct(x):
    return f"{x * 100:.0f}%"


def _tag(cat):
    return f"<span class='tag' style='--c:{SECTION_COLOR.get(cat, '#333')}'>{_esc(cat)}</span>"


def _conf(x):
    return (f"<span class='conf'><span class='cbar'><span style='width:{x * 100:.0f}%'></span></span>"
            f"{_pct(x)}</span>")


def _table(headers, rows, empty="Nothing to show."):
    """headers: list of (label, css class); rows: list of lists of ready-made HTML cells."""
    if not rows:
        return f"<div class='empty-note'>{empty}</div>"
    head = "".join(f"<th class='{c}'>{_esc(h)}</th>" for h, c in headers)
    body = "".join("<tr>" + "".join(f"<td class='{c}'>{cell}</td>" for (_, c), cell in zip(headers, r)) + "</tr>"
                   for r in rows)
    return f"<div class='tbl-wrap'><table class='tbl'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def _chips(counts):
    return "<div class='chips'>" + "".join(f"{_tag(c)}<b>{n}</b>" for c, n in counts.items()) + "</div>"


def _n(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def masthead():
    return ("<div class='masthead'><h1>The News Catalog</h1>"
            "<div class='dateline'><span>Automatic news sorting</span><span>Sorted by machine, checked by you</span>"
            f"<span>{len(nc.CLASSES)} sections · {_n(nc.stats()['total'], 'article')} on file</span></div></div>")


# ---------------------------------------------------------------- Classify tab

def _prob_rows(probs, highlight):
    rows = []
    for cat, p in probs.items():
        cls = "row top" if cat == highlight else "row"
        rows.append(
            f"<div class='{cls}'><span class='lbl'>{_esc(cat)}</span>"
            f"<span class='track'><span class='fill' style='width:{p * 100:.1f}%'></span></span>"
            f"<span class='val'>{_pct(p)}</span></div>"
        )
    return "<div class='probs'>" + "".join(rows) + "</div>"


def _result_html(r, note="", words=None):
    cat = r["category"]
    color = SECTION_COLOR.get(cat, "#333")
    if cat == "Uncertain":
        verdict = (f"<p class='sub'>Leaning <b>{_esc(r['top_guess'])}</b> at {_pct(r['confidence'])}, "
                   f"which is under the {_pct(nc.UNCERTAIN_T)} bar we require to file it.</p>")
    else:
        verdict = f"<p class='sub'>Confidence {_pct(r['confidence'])}</p>"
    warn = f"<p class='warn'>{_esc(r['warning'])}</p>" if r["warning"] else ""
    note = f"<p class='note'>{_esc(note)}</p>" if note else ""
    why = ""
    if words:
        why = (f"<div class='kicker'>Words pointing to {_esc(r['top_guess'])}</div><div class='words'>"
               + "".join(f"<span>{_esc(w)}</span>" for w, _ in words) + "</div>")
    return (f"<div class='result'><div class='kicker'>Filed under</div>"
            f"<div class='section' style='color:{color}'>{_esc(cat)}</div>{verdict}{warn}{why}"
            f"<div class='rule'></div><div class='kicker'>All sections</div>"
            f"{_prob_rows(r['probabilities'], r['top_guess'])}{note}</div>")


EMPTY_RESULT = ("<div class='result empty'><div class='kicker'>Filed under</div>"
                "<p class='sub'>Paste an article on the left and press Classify.</p></div>")


def classify_text(title, text, save):
    if not text or not text.strip():
        return "<div class='result empty'><p class='warn'>Paste the article text first.</p></div>", gr.skip()
    r = nc.predict(text, title or "")
    note = ""
    if save:
        n = nc.add_articles(pd.DataFrame({"title": [title or ""], "text": [text]}), source="User Upload")
        note = "Saved to the catalog." if n else "Already in the catalog, so it was not added again."
    return _result_html(r, note, nc.explain(text, title or "", r["top_guess"], k=8)), masthead()


# ---------------------------------------------------------------- Upload tab

def _read_upload(path, layout=SPLIT, on_page=None):
    """Returns (DataFrame with title/text[/page], error, note)."""
    low = path.lower()
    if low.endswith(pr.SUPPORTED):
        try:
            arts, info = pr.read_document(path, split=layout != WHOLE, on_page=on_page)
        except Exception as e:  # damaged PDF, unreadable image
            return None, f"Could not read that file ({_esc(e)}).", ""
        note = f"{info['pages']} page(s) read"
        if info["ocr_pages"]:
            note += f", {info['ocr_pages']} with OCR (text recognised from the image)"
        if info["skipped"]:
            note += f"; {info['skipped']} short piece(s) skipped (captions, adverts, page headers)"
        note += "."
        if layout == WHOLE and info["pages"] > 1:
            note += (f" The whole {info['pages']}-page file was read as ONE article, so its topics are mixed. "
                     f"Choose “{SPLIT}” to classify each story separately.")
        if not arts:
            return None, ("No article text found. If this is a photo, try a sharper, straighter picture with good light; "
                          f"if the page holds a single story, choose <b>{WHOLE}</b>."), ""
        return pd.DataFrame(arts)[["title", "text", "page"]], None, note
    if low.endswith(".txt"):
        with open(path, encoding="utf-8", errors="replace") as f:
            body = f.read()
        lines = [ln for ln in body.strip().splitlines() if ln.strip()]
        return pd.DataFrame({"title": [lines[0][:200] if lines else ""], "text": [body]}), None, ""
    if low.endswith(".csv"):
        try:
            df = pd.read_csv(path, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(path, encoding="latin-1")
        except Exception as e:  # malformed CSV
            return None, f"Could not read that CSV ({_esc(e)}).", ""
        df.columns = [str(c).strip().lower() for c in df.columns]
        if "text" not in df.columns:
            return None, "The CSV needs a column named <code>text</code> (and optionally <code>title</code>).", ""
        if "title" not in df.columns:
            df["title"] = ""
        return df[["title", "text"]], None, ""
    return None, "Supported files: .txt, .csv, .pdf and images (.png, .jpg, .jpeg, .webp, .bmp, .tif).", ""


def _no_download():
    return gr.DownloadButton(visible=False)


def classify_file(file, layout, save, progress=gr.Progress()):
    if file is None:
        return "<p class='warn'>Choose a file first.</p>", "", _no_download(), gr.skip()
    path = file if isinstance(file, str) else file.name
    progress(0, desc="Reading the file")
    df, err, read_note = _read_upload(path, layout, lambda d, t: progress(d / t, desc=f"Reading page {d} of {t}"))
    if err:
        return f"<p class='warn'>{err}</p>", "", _no_download(), gr.skip()
    df["title"] = df["title"].fillna("").astype(str)
    df["text"] = df["text"].fillna("").astype(str)
    df = df[df["text"].str.strip() != ""].reset_index(drop=True)
    if df.empty:
        return "<p class='warn'>No article text found in that file.</p>", "", _no_download(), gr.skip()
    progress(1, desc="Classifying")
    pred = nc.predict_many(df["text"].tolist(), df["title"].tolist())

    show_page = "page" in df and df["page"].nunique() > 1
    headers = ([("Page", "pg")] if show_page else []) + [
        ("Headline", "title"), ("Section", "sec"), ("Confidence", "cf"), ("Opening", "open")]
    rows = []
    for i, r in df.iterrows():
        p = pred.iloc[i]
        title = _esc(r["title"]) if r["title"].strip() else "<i class='muted'>(no headline found)</i>"
        opening = _esc(r["text"][:260]) + ("…" if len(r["text"]) > 260 else "")
        extra = f"<div class='muted small'>leaning {_esc(p['top_guess'])}</div>" if p["category"] == "Uncertain" else ""
        rows.append(([str(r["page"])] if show_page else [])
                    + [title, _tag(p["category"]) + extra, _conf(p["confidence"]), opening])

    msg = f"<div class='summary'><p><b>{len(df)}</b> article(s) read. {_esc(read_note)}"
    if save:
        n = nc.add_articles(df[["title", "text"]], source="User Upload")
        msg += f" <b>{n}</b> new article(s) added to the catalog."
    msg += f"</p>{_chips(pred['category'].value_counts())}</div>"

    out_path = os.path.join(nc.BASE, "results", "upload_predictions.csv")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    pd.concat([df.drop(columns=["text"]), pred[["category", "top_guess", "confidence"]], df[["text"]]], axis=1).to_csv(
        out_path, index=False)
    return msg, _table(headers, rows), gr.DownloadButton("Download results (CSV)", value=out_path, visible=True), masthead()


# ---------------------------------------------------------------- Catalog and Overview tabs

def browse(category, source, keyword):
    if nc.stats()["total"] == 0:
        return "", _table([], [], empty="The catalog is empty. Classify an article or upload a file with "
                                        "<b>Add to catalog</b> ticked, and it will appear here.")
    df = nc.query(category=category, source=source, keyword=(keyword or "").strip(), limit=300)
    rows = [[str(r.id), _esc(r.title) if r.title else "<i class='muted'>(no headline)</i>", _tag(r.category),
             _conf(r.confidence), _esc(r.source), _esc((r.preview or "")[:200]) + "…"] for r in df.itertuples()]
    headers = [("#", "pg"), ("Headline", "title"), ("Section", "sec"), ("Confidence", "cf"), ("Source", "src"),
               ("Opening", "open")]
    note = f"<p class='note'>{len(df)} result(s){' (showing the newest 300)' if len(df) == 300 else ''}.</p>"
    return note, _table(headers, rows, empty="No articles match. Try another section, source or keyword.")


def refresh_sources(current):
    choices = ["All"] + nc.sources()
    return gr.Dropdown(choices=choices, value=current if current in choices else "All")


def _bar_list(df, key):
    if df.empty:
        return "<p class='sub'>Nothing yet.</p>"
    top = df["n"].max()
    rows = []
    for r in df.itertuples():
        name = getattr(r, key)
        color = SECTION_COLOR.get(name, "#333") if key == "category" else "#333"
        rows.append(
            f"<div class='row'><span class='lbl'>{_esc(name)}</span>"
            f"<span class='track'><span class='fill' style='width:{r.n / top * 100:.1f}%;background:{color}'></span></span>"
            f"<span class='val'>{r.n:,}</span></div>"
        )
    return "<div class='probs wide'>" + "".join(rows) + "</div>"


def dashboard():
    s = nc.stats()
    acc = s["accuracy_by_source"]
    uncertain = int(s["by_category"].loc[s["by_category"]["category"] == "Uncertain", "n"].sum())
    figures = [
        (f"{s['total']:,}", "articles in the catalog"),
        (f"{len(s['by_source'])}", "sources"),
        (f"{uncertain:,}", "held back as uncertain"),
    ]
    if not acc.empty:
        best = acc.sort_values("labeled", ascending=False).iloc[0]
        figures.append((_pct(best["accuracy"]), f"correct on {int(best['labeled']):,} labelled test articles"))
        figures.append((_pct(best["filed_accuracy"]), f"correct when confident ({_pct(best['held_back'])} held back)"))
    fig_html = "".join(f"<div class='fig'><div class='num'>{a}</div><div class='cap'>{b}</div></div>" for a, b in figures)
    return (
        f"<div class='figs'>{fig_html}</div>"
        f"<div class='cols'><div><h3>By section</h3>{_bar_list(s['by_category'], 'category')}</div>"
        f"<div><h3>By source</h3>{_bar_list(s['by_source'], 'source')}</div></div>"
        f"<p class='sub small'>Model: {_esc(nc.load_model()['name'])}</p>"
    )


# ---------------------------------------------------------------- look and feel

INK, PAPER, MUTED, LINE, ACCENT, PAPER2 = "#1a1a1a", "#fbf9f4", "#6b6457", "#d9d3c7", "#8c2f39", "#f3efe6"

THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.neutral,
    neutral_hue=gr.themes.colors.stone,
    radius_size=gr.themes.sizes.radius_none,
    font=["Segoe UI", "Source Sans 3", "Arial", "sans-serif"],
).set(
    body_background_fill=PAPER, body_text_color=INK, body_text_color_subdued=MUTED,
    background_fill_primary=PAPER, background_fill_secondary=PAPER2,
    block_background_fill=PAPER, block_border_color=LINE, block_border_width="1px", block_shadow="none",
    block_label_text_color=MUTED, block_title_text_color=INK, block_label_background_fill=PAPER2,
    border_color_primary=LINE, color_accent=INK, color_accent_soft=PAPER2,
    input_background_fill="#ffffff", input_border_color="#cfc8ba", input_border_color_focus=INK, input_shadow="none",
    checkbox_background_color="#ffffff", checkbox_border_color="#8a8274",
    checkbox_background_color_selected=INK, checkbox_border_color_selected=INK,
    checkbox_label_background_fill="#ffffff", checkbox_label_background_fill_hover=PAPER2,
    checkbox_label_background_fill_selected=PAPER2, checkbox_label_border_color=LINE,
    checkbox_label_border_color_selected=INK, checkbox_label_border_width="1px",
    checkbox_label_text_color=INK, checkbox_label_text_color_selected=INK,
    button_primary_background_fill=INK, button_primary_background_fill_hover=ACCENT,
    button_primary_text_color=PAPER, button_primary_border_color=INK,
    button_secondary_background_fill="transparent", button_secondary_background_fill_hover=PAPER2,
    button_secondary_text_color=INK, button_secondary_border_color=INK,
    button_large_radius="0px", button_small_radius="0px", button_primary_shadow="none", button_secondary_shadow="none",
)
# The app has one look: copy every light value onto its dark-mode twin, so a browser in dark mode changes nothing.
for _k in list(vars(THEME)):
    if _k.endswith("_dark") and hasattr(THEME, _k[:-5]):
        setattr(THEME, _k, getattr(THEME, _k[:-5]))

# Also ask Gradio for its light mode explicitly (otherwise it follows the browser's setting).
HEAD = """<script>
(function () { var u = new URL(window.location.href);
  if (u.searchParams.get('__theme') !== 'light') { u.searchParams.set('__theme', 'light'); window.location.replace(u.href); } })();
</script>"""

CSS = f"""
.gradio-container {{ max-width: 1120px !important; width: 100% !important; margin: 0 auto !important; }}
.gradio-container .main, .gradio-container .contain, .gradio-container .tabs, .gradio-container .tabitem {{ width: 100%; }}
footer {{ display: none !important; }}

.masthead {{ text-align: center; border-bottom: 3px double {INK}; padding: 14px 0 8px; margin-bottom: 4px; }}
.masthead h1 {{ font-family: Georgia, 'Times New Roman', serif; font-size: 44px; font-weight: 700; letter-spacing: -0.5px;
  margin: 0; color: {INK}; }}
.masthead .dateline {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px 16px; font-size: 12px;
  text-transform: uppercase; letter-spacing: 1.5px; color: {MUTED}; border-top: 1px solid {INK}; margin-top: 10px; padding-top: 6px; }}

button[role='tab'] {{ font-family: Georgia, serif !important; font-size: 16px !important; }}
button.primary {{ text-transform: uppercase; letter-spacing: 1px; }}
button.secondary {{ border: 1px solid {INK} !important; }}
.search-btn {{ align-self: flex-end !important; height: 44px !important; margin-bottom: 1px; }}
textarea, input[type=text] {{ font-family: Georgia, serif !important; font-size: 15px !important; }}
.help {{ font-size: 14px; color: {MUTED}; line-height: 1.5; margin: 4px 0 2px; }}
.help b {{ color: {INK}; }}
.actions {{ align-items: stretch !important; }}
.actions > * {{ min-height: 44px; }}

.result {{ font-family: Georgia, serif; padding: 4px 4px 4px 22px; border-left: 1px solid {LINE}; min-height: 320px; }}
.kicker {{ font-family: 'Segoe UI', Arial, sans-serif; text-transform: uppercase; letter-spacing: 1.5px; font-size: 11px;
  color: {MUTED}; margin: 4px 0; }}
.section {{ font-size: 42px; font-weight: 700; line-height: 1.1; margin: 2px 0 6px; }}
.sub {{ color: {MUTED}; margin: 0 0 8px; font-size: 15px; }}
.small {{ font-size: 12px; }}
.muted {{ color: {MUTED}; }}
.warn {{ border-left: 3px solid #a0711f; padding: 6px 10px; background: #f6efdf; font-size: 14px; color: #5a4310; }}
.note {{ font-size: 14px; color: {INK}; }}
.words {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 6px; }}
.words span {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; padding: 2px 8px; border: 1px solid {LINE};
  background: #fff; color: {INK}; }}
.rule {{ border-top: 1px solid {LINE}; margin: 14px 0 10px; }}
.probs .row {{ display: grid; grid-template-columns: 110px 1fr 44px; gap: 10px; align-items: center;
  font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; padding: 3px 0; color: {MUTED}; }}
.probs.wide .row {{ grid-template-columns: 130px 1fr 60px; }}
.probs .row.top {{ color: {INK}; font-weight: 600; }}
.track {{ height: 8px; background: #ece7dc; display: block; }}
.fill {{ height: 8px; background: #9b9384; display: block; }}
.row.top .fill {{ background: {INK}; }}
.val {{ text-align: right; font-variant-numeric: tabular-nums; }}

.summary p {{ margin: 6px 0 8px; font-size: 14px; }}
.chips {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px 4px; margin-bottom: 6px; }}
.chips b {{ font-size: 13px; margin-right: 12px; font-variant-numeric: tabular-nums; }}
.tag {{ display: inline-block; font-size: 12px; font-weight: 600; letter-spacing: .3px; color: var(--c);
  border: 1px solid var(--c); padding: 1px 7px; white-space: nowrap; background: #fff; }}
.tbl-wrap {{ max-height: 640px; overflow: auto; border: 1px solid {LINE}; background: #fff; }}
.tbl {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
.tbl th {{ position: sticky; top: 0; background: {PAPER2}; text-align: left; font-size: 11px; text-transform: uppercase;
  letter-spacing: 1.2px; color: {MUTED}; padding: 8px 10px; border-bottom: 1px solid {INK}; white-space: nowrap; z-index: 1; }}
.tbl td {{ padding: 9px 10px; border-bottom: 1px solid #eee9df; vertical-align: top; color: {INK}; }}
.tbl tr:hover td {{ background: #fdfcf8; }}
.tbl td.title {{ font-family: Georgia, serif; font-weight: 700; min-width: 220px; }}
.tbl td.open {{ color: #4a453c; font-size: 13px; line-height: 1.45; min-width: 280px; }}
.tbl td.pg, .tbl th.pg {{ width: 44px; text-align: right; color: {MUTED}; font-variant-numeric: tabular-nums; }}
.tbl td.sec, .tbl td.cf, .tbl td.src {{ white-space: nowrap; }}
.conf {{ display: inline-flex; align-items: center; gap: 6px; font-variant-numeric: tabular-nums; font-size: 13px; }}
.cbar {{ width: 46px; height: 6px; background: #ece7dc; display: inline-block; }}
.cbar span {{ display: block; height: 6px; background: {INK}; }}
.empty-note {{ padding: 28px; text-align: center; color: {MUTED}; border: 1px dashed {LINE}; font-size: 14px; }}

.figs {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); border-top: 2px solid {INK};
  border-bottom: 1px solid {LINE}; margin: 8px 0 18px; }}
.fig {{ padding: 14px 16px; border-right: 1px solid {LINE}; }}
.fig:last-child {{ border-right: none; }}
.num {{ font-family: Georgia, serif; font-size: 34px; font-weight: 700; }}
.cap {{ font-size: 13px; color: {MUTED}; }}
.cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 36px; }}
.cols h3 {{ font-family: Georgia, serif; font-size: 18px; border-bottom: 1px solid {INK}; padding-bottom: 4px; }}
@media (max-width: 760px) {{ .cols {{ grid-template-columns: 1fr; }} .result {{ border-left: none; padding-left: 0; }}
  .masthead h1 {{ font-size: 32px; }} }}
"""

# ---------------------------------------------------------------- layout

with gr.Blocks(title="News Catalog") as demo:
    head = gr.HTML(masthead())

    with gr.Tab("Classify"):
        with gr.Row(equal_height=False):
            with gr.Column(scale=3):
                t_title = gr.Textbox(label="Headline", placeholder="Optional")
                t_text = gr.Textbox(label="Article", lines=14, placeholder="Paste the full article. Longer text gives a better answer.")
                with gr.Row(elem_classes="actions"):
                    t_save = gr.Checkbox(label="Add to catalog", value=False, scale=2, min_width=150)
                    t_clear = gr.Button("Clear", variant="secondary", scale=1, min_width=90)
                    t_btn = gr.Button("Classify", variant="primary", scale=1, min_width=110)
            with gr.Column(scale=2):
                t_out = gr.HTML(EMPTY_RESULT)
        t_btn.click(classify_text, [t_title, t_text, t_save], [t_out, head])
        t_clear.click(lambda: ("", "", EMPTY_RESULT), None, [t_title, t_text, t_out])

    with gr.Tab("Upload"):
        gr.HTML("<p class='help'>Upload a newspaper <b>PDF</b> or a <b>photo</b> of a page (.jpg, .png …) and each story "
                "on it is found and classified. Scanned pages and photos are read with OCR, which takes a few seconds a "
                "page; a sharp, straight photo in good light reads best. You can also upload a <b>.txt</b> file (one "
                "article, first line = headline) or a <b>.csv</b> with a <code>text</code> column and an optional "
                "<code>title</code> column.</p>")
        with gr.Row(equal_height=True):
            f_in = gr.File(label="File", file_types=[".txt", ".csv", *pr.SUPPORTED], scale=3, height=190)
            with gr.Column(scale=2, min_width=300):
                f_layout = gr.Radio([SPLIT, WHOLE], value=SPLIT, label="A PDF or photo holds",
                                    info="Choose “One article” only for a single story.")
                f_save = gr.Checkbox(label="Add to catalog", value=False)
                f_btn = gr.Button("Classify file", variant="primary")
        f_msg = gr.HTML()
        f_table = gr.HTML()
        f_dl = gr.DownloadButton("Download results (CSV)", visible=False, variant="secondary")
        f_btn.click(classify_file, [f_in, f_layout, f_save], [f_msg, f_table, f_dl, head])

    with gr.Tab("Catalog") as c_tab:
        with gr.Row(equal_height=False):
            b_cat = gr.Dropdown(["All"] + nc.CLASSES + ["Uncertain"], value="All", label="Section", scale=2)
            b_src = gr.Dropdown(["All"] + nc.sources(), value="All", label="Source", scale=2)
            b_kw = gr.Textbox(label="Keyword", placeholder="e.g. election", scale=3)
            b_btn = gr.Button("Search", variant="primary", scale=1, min_width=110, elem_classes="search-btn")
        b_msg = gr.HTML()
        b_table = gr.HTML()
        for trigger in (b_btn.click, b_kw.submit, b_cat.change, b_src.change):
            trigger(browse, [b_cat, b_src, b_kw], [b_msg, b_table])
        c_tab.select(refresh_sources, b_src, b_src).then(browse, [b_cat, b_src, b_kw], [b_msg, b_table])

    with gr.Tab("Overview") as d_tab:
        d_html = gr.HTML()
        d_tab.select(dashboard, None, d_html)

    demo.load(masthead, None, head)

if __name__ == "__main__":
    demo.launch(
        server_name=os.environ.get("NEWSCATALOG_HOST", "127.0.0.1"),
        server_port=int(os.environ.get("NEWSCATALOG_PORT", "7860")),
        share=os.environ.get("NEWSCATALOG_SHARE") == "1",
        theme=THEME,
        css=CSS,
        head=HEAD,
    )
