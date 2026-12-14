"""Redraw every project chart for the dissertation in the report's typeface (Computer Modern), at print resolution.

    ..\\.venv\\Scripts\\python make_figures.py

Figures 01-10 are produced by re-running the plotting code of notebooks 01 and 02 in a sandbox: every file write
(CSV, model) is switched off, so the data, results and models of the project are NOT touched; only the PNG files
are written, into dissertation/assets/. Figures 12-14 (neural models) are drawn from the saved training logs
in notebooks/03_neural_models.ipynb, results/all_models_comparison.csv and the saved TextCNN model, so nothing
is retrained.
"""
import json
import os
import re
import sys
import warnings

import matplotlib

matplotlib.use("Agg")
import joblib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
NB = os.path.join(BASE, "notebooks")
OUT = os.path.join(HERE, "assets")
FONTS = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
DPI = 220

STYLE = {
    "font.family": "serif", "font.serif": ["cmr10"], "mathtext.fontset": "cm", "axes.unicode_minus": False,
    "axes.formatter.use_mathtext": True, "font.size": 10, "axes.titlesize": 10.5, "axes.titleweight": "normal",
    "axes.labelsize": 10, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": 9, "legend.frameon": False,
    "axes.edgecolor": "#333333", "axes.linewidth": 0.6, "grid.color": "#d9d9d9", "grid.linewidth": 0.5,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.bbox": "tight", "savefig.pad_inches": 0.04,
}
PALETTE = ["#3b5b92", "#c8553d", "#5b8e7d", "#d9a441", "#7d5ba6", "#8c8c8c", "#4f9dc6", "#b86f8f"]


def apply_style():
    plt.rcParams.update(STYLE)
    plt.rcParams["axes.prop_cycle"] = matplotlib.cycler(color=PALETTE)


# ------------------------------------------------------------------ sandbox patches
_orig_set_theme = sns.set_theme
sns.set_theme = lambda *a, **k: (_orig_set_theme(style="whitegrid", palette=PALETTE), apply_style())
sns.set = sns.set_theme
pd.DataFrame.to_csv = lambda *a, **k: None
pd.Series.to_csv = lambda *a, **k: None
joblib.dump = lambda *a, **k: None
plt.show = lambda *a, **k: None
_orig_savefig = plt.savefig
written = []


def _savefig(path, *a, **k):
    name = os.path.basename(str(path))
    k["dpi"] = DPI
    _orig_savefig(os.path.join(OUT, name), *a, **k)
    written.append(name)
    print("  wrote", name)


plt.savefig = _savefig
import wordcloud  # noqa: E402

_WC = wordcloud.WordCloud


class _CMWordCloud(_WC):
    def __init__(self, *a, **k):
        k.setdefault("font_path", os.path.join(FONTS, "cmr10.ttf"))
        k.setdefault("colormap", "cividis")
        super().__init__(*a, **k)


wordcloud.WordCloud = _CMWordCloud


def run_notebook(fname, stop_after=None):
    cells = json.load(open(os.path.join(NB, fname), encoding="utf-8"))["cells"]
    ns = {"display": lambda *a, **k: None, "__name__": "__nb__"}
    cwd = os.getcwd()
    os.chdir(NB)
    try:
        for c in cells:
            if c["cell_type"] != "code":
                continue
            src = "".join(c["source"])
            src = src.replace("from wordcloud import WordCloud", "from wordcloud import WordCloud; WordCloud = __import__('wordcloud').WordCloud")
            exec(compile(src, fname, "exec"), ns)
            apply_style()
            if stop_after and stop_after in src:
                break
    finally:
        os.chdir(cwd)
    return ns


# ------------------------------------------------------------------ neural figures (no retraining)
def neural_figures():
    cells = json.load(open(os.path.join(NB, "03_neural_models.ipynb"), encoding="utf-8"))["cells"]
    text = "\n".join("".join(o.get("text", [])) for c in cells for o in c.get("outputs", []))
    runs, cur = [], []
    for line in text.splitlines():
        m = re.search(r"val_accuracy: ([\d.]+) - val_loss: ([\d.]+)", line)
        if m:
            cur.append((float(m.group(1)), float(m.group(2))))
        elif line.startswith("{'model'") and cur:
            info = eval(line, {"np": np, "__builtins__": {}})  # the notebook printed a plain dict
            runs.append((f"{info['model']} ({info['max_len']} words)", cur))
            cur = []
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.4))
    for (name, h), col in zip(runs, PALETTE):
        ep = range(1, len(h) + 1)
        axes[0].plot(ep, [v for _, v in h], marker="o", ms=3, lw=1.2, color=col, label=name)
        axes[1].plot(ep, [a for a, _ in h], marker="o", ms=3, lw=1.2, color=col, label=name)
    axes[0].set_ylabel("Validation loss")
    axes[1].set_ylabel("Validation accuracy")
    for a in axes:
        a.set_xlabel("Epoch")
        a.grid(alpha=0.6)
    axes[1].legend(loc="lower right")
    fig.tight_layout()
    plt.savefig("12_neural_training_curves.png")
    plt.close(fig)

    allm = pd.read_csv(os.path.join(BASE, "results", "all_models_comparison.csv")).sort_values("test_macroF1")
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    cols = [PALETTE[0] if f == "classical" else PALETTE[1] for f in allm["family"]]
    ax.barh(allm["model"], allm["test_macroF1"], color=cols, height=0.62)
    for i, v in enumerate(allm["test_macroF1"]):
        ax.text(v + 0.003, i, f"{v:.3f}", va="center", fontsize=9)
    ax.set_xlim(0.6, 0.87)
    ax.set_xlabel("Macro-F1 on the test set (854 articles)")
    ax.grid(axis="x", alpha=0.6)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=PALETTE[0], label="Classical"), Patch(color=PALETTE[1], label="Neural")], loc="lower right")
    fig.tight_layout()
    plt.savefig("13_all_models_comparison.png")
    plt.close(fig)

    import keras
    from sklearn.metrics import confusion_matrix
    meta = json.load(open(os.path.join(BASE, "models", "best_neural_meta.json")))
    model = keras.models.load_model(os.path.join(BASE, "models", f"best_neural_{meta['model']}_{meta['max_len']}.keras"))
    test = pd.read_csv(os.path.join(BASE, "data", "processed", "test.csv"))
    x = (test["title"].fillna("") + ". " + test["text"].fillna("")).str.lower().values
    pred = np.array(meta["classes"])[model.predict(keras.ops.convert_to_tensor(x.reshape(-1, 1)), verbose=0).argmax(1)]
    cm = confusion_matrix(test["label"], pred, labels=meta["classes"], normalize="true")
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    sns.heatmap(cm, annot=True, fmt=".2f", cmap="Greys", vmin=0, vmax=1, cbar=False, ax=ax, linewidths=0.4, linecolor="white",
                xticklabels=meta["classes"], yticklabels=meta["classes"], annot_kws={"fontsize": 8})
    ax.set_xlabel("Predicted class")
    ax.set_ylabel("True class")
    ax.tick_params(axis="x", rotation=40)
    fig.tight_layout()
    plt.savefig("14_confusion_matrix_neural.png")
    plt.close(fig)


def main():
    apply_style()
    print("Notebook 1 (data, EDA)...")
    run_notebook("01_data_eda_cleaning.ipynb")
    print("Notebook 2 (classical models)...")
    run_notebook("02_classical_models.ipynb", stop_after="10_per_class_f1_classical.png")
    print("Neural model figures...")
    neural_figures()
    print("Done:", ", ".join(sorted(set(written))))


if __name__ == "__main__":
    sys.exit(main())
