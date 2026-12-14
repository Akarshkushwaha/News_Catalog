"""Build a Word (.docx) version of the dissertation from the same sources as the PDF.

    ..\\.venv\\Scripts\\python make_docx.py

Reads front.html, content_1_3.html and content_4_6.html (with the CONFIG of build.py), numbers chapters,
sections, figures, tables and equations the same way as the PDF, and writes News_Catalog_Dissertation.docx.
The Contents, List of Tables and List of Figures are real Word fields: Word fills them in when the file is
opened (answer "Yes" to "update fields"), or right-click a list > Update Field.
"""
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from bs4 import BeautifulSoup, NavigableString, Tag  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.section import WD_SECTION  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Inches, Pt, RGBColor  # noqa: E402

import build  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
EQDIR = os.path.join(HERE, "assets", "eq_png")
FONT = "Times New Roman"
TEXT_W = 6.0  # inches between the margins (A4, 1.25 in margins)
ALIGN = {"l": WD_ALIGN_PARAGRAPH.LEFT, "r": WD_ALIGN_PARAGRAPH.RIGHT, "c": WD_ALIGN_PARAGRAPH.CENTER}


# ------------------------------------------------------------------ helpers
def eq_pngs():
    """PNG copies of the equations (Word cannot embed the SVGs through python-docx)."""
    src = open(os.path.join(HERE, "make_assets.py"), encoding="utf-8").read()
    ns = {}
    exec(re.search(r"EQ = \{.*?\n\}", src, re.S).group(0), ns)
    os.makedirs(EQDIR, exist_ok=True)
    plt.rcParams.update({"font.family": "serif", "font.serif": ["cmr10"], "mathtext.fontset": "cm"})
    sizes = {}
    for name, tex in ns["EQ"].items():
        fig = plt.figure(figsize=(0.01, 0.01))
        fig.text(0, 0, tex, fontsize=12)
        path = os.path.join(EQDIR, name + ".png")
        fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.02, transparent=True)
        plt.close(fig)
        from PIL import Image
        w, _ = Image.open(path).size
        sizes[name] = w / 300  # inches at the size it was typeset
    return sizes


def field(par, instr, placeholder="Right-click and choose Update Field."):
    run = par.add_run()
    for kind, text in (("begin", None), ("instr", instr), ("separate", None), ("text", placeholder), ("end", None)):
        if kind == "instr":
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = text
            run._r.append(el)
        elif kind == "text":
            r = par.add_run(text); run = par.add_run()
        else:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind)
            run._r.append(el)


def set_cell_borders(table):
    """Booktabs look: rule above and below the table and under the header row."""
    tbl = table._tbl
    pr = tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge, sz in (("top", 12), ("bottom", 12)):
        e = OxmlElement(f"w:{edge}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(sz)); e.set(qn("w:color"), "000000")
        b.append(e)
    for edge in ("left", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}"); e.set(qn("w:val"), "nil"); b.append(e)
    pr.append(b)
    for cell in table.rows[0].cells:
        tcPr = cell._tc.get_or_add_tcPr()
        bd = OxmlElement("w:tcBorders"); e = OxmlElement("w:bottom")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "6"); e.set(qn("w:color"), "000000")
        bd.append(e); tcPr.append(bd)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trPr.append(h)


def page_number_footer(section, fmt):
    section.footer.is_linked_to_previous = False
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    field(p, "PAGE", "1")
    pg = OxmlElement("w:pgNumType"); pg.set(qn("w:fmt"), fmt); pg.set(qn("w:start"), "1")
    section._sectPr.append(pg)


# ------------------------------------------------------------------ document
class Writer:
    def __init__(self):
        self.d = Document()
        self.refs = {}
        self.eqw = eq_pngs()
        self.setup()

    def setup(self):
        d = self.d
        s = d.sections[0]
        s.page_width, s.page_height = Inches(8.27), Inches(11.69)
        s.left_margin = s.right_margin = Inches(1.25)
        s.top_margin = s.bottom_margin = Inches(1.0)
        st = d.styles
        n = st["Normal"]
        n.font.name = FONT; n.font.size = Pt(12)
        n.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        pf = n.paragraph_format
        pf.line_spacing = 1.5; pf.space_after = Pt(6); pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for name, size, before, after in (("Heading 1", 18, 0, 24), ("Heading 2", 14, 18, 6), ("Heading 3", 12, 12, 4)):
            h = st[name]
            h.font.name = FONT; h.font.size = Pt(size); h.font.bold = True; h.font.italic = False
            h.font.color.rgb = RGBColor(0, 0, 0)
            rpr = h.element.get_or_add_rPr(); rf = rpr.find(qn("w:rFonts"))
            if rf is None:
                rf = OxmlElement("w:rFonts"); rpr.append(rf)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rf.set(qn(a), FONT)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                rf.attrib.pop(qn(a), None)
            h.paragraph_format.space_before = Pt(before); h.paragraph_format.space_after = Pt(after)
            h.paragraph_format.line_spacing = 1.15; h.paragraph_format.keep_with_next = True
            h.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        st["Heading 1"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for name in ("Figure Caption", "Table Caption"):
            c = st.add_style(name, 1); c.base_style = n
            c.font.size = Pt(11); c.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            c.paragraph_format.line_spacing = 1.15; c.paragraph_format.space_after = Pt(0)
        src = st.add_style("Source Note", 1); src.base_style = n
        src.font.size = Pt(9.5); src.font.italic = True
        src.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER; src.paragraph_format.line_spacing = 1.0
        src.paragraph_format.space_after = Pt(12)
        tc = st.add_style("Table Text", 1); tc.base_style = n
        tc.font.size = Pt(10.5); tc.paragraph_format.line_spacing = 1.0
        tc.paragraph_format.space_after = Pt(1); tc.paragraph_format.space_before = Pt(1)
        for i in (1, 2, 3):  # Contents / list entries: single-spaced
            try:
                ts = st[f"TOC {i}"]
            except KeyError:
                ts = st.add_style(f"TOC {i}", 1); ts.base_style = n
            ts.paragraph_format.line_spacing = 1.15; ts.paragraph_format.space_after = Pt(3)
            ts.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            ts.font.bold = False
        # Word asks to refresh the Contents/lists when the file is opened
        upd = OxmlElement("w:updateFields"); upd.set(qn("w:val"), "true")
        d.settings.element.append(upd)

    # ---------------- inline content
    def inline(self, par, node, fmt=None):
        fmt = fmt or {}
        for ch in node.children:
            if isinstance(ch, NavigableString):
                text = re.sub(r"\s+", " ", str(ch))
                if not text:
                    continue
                r = par.add_run(text)
                r.bold = fmt.get("b"); r.italic = fmt.get("i")
                if fmt.get("code"):
                    r.font.name = "Courier New"; r.font.size = Pt(10.5)
                if fmt.get("sub"):
                    r.font.subscript = True
                if fmt.get("sup"):
                    r.font.superscript = True
                if fmt.get("size"):
                    r.font.size = Pt(fmt["size"])
            elif isinstance(ch, Tag):
                n = ch.name
                if n == "br":
                    par.add_run().add_break()
                elif n == "a" and "ref" in (ch.get("class") or []):
                    r = par.add_run(self.refs.get(ch.get("data-to"), "??")); r.bold = fmt.get("b"); r.italic = fmt.get("i")
                elif n in ("b", "strong"):
                    self.inline(par, ch, {**fmt, "b": True})
                elif n in ("i", "em"):
                    self.inline(par, ch, {**fmt, "i": True})
                elif n == "code":
                    self.inline(par, ch, {**fmt, "code": True})
                elif n == "sub":
                    self.inline(par, ch, {**fmt, "sub": True})
                elif n == "sup":
                    self.inline(par, ch, {**fmt, "sup": True})
                else:
                    self.inline(par, ch, fmt)

    def para(self, node, style=None, indent=True, align=None):
        p = self.d.add_paragraph(style=style)
        if indent:
            p.paragraph_format.first_line_indent = Inches(0.4)
        if align is not None:
            p.alignment = align
        self.inline(p, node)
        return p

    def centred(self, text, size=12, bold=False, italic=False, before=0, after=0):
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(before); p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.line_spacing = 1.15
        for i, line in enumerate(text.split("\n")):
            if i:
                p.add_run().add_break()
            r = p.add_run(line); r.font.size = Pt(size); r.bold = bold; r.italic = italic
        return p

    def page_break(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def fm_heading(self, text):
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(18)
        r = p.add_run(text); r.bold = True; r.font.size = Pt(16); r.underline = True

    # ---------------- front matter
    def front(self, v):
        c = build.CONFIG
        logo = os.path.join(ASSETS, "logo.png")
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.add_run().add_picture(logo, width=Inches(1.15))
        self.centred(f"{v['TITLE_L1']}\n{v['TITLE_L2']}\n{v['TITLE_L3']}", 17, True, before=18)
        self.centred("DISSERTATION REPORT", 12, True, before=18)
        self.centred("Submitted in partial fulfillment of the requirements\nfor the award of the degree\nof", 12, italic=True, before=10)
        self.centred(v["DEGREE"], 14, True, before=8)
        self.centred("in", 12)
        self.centred(v["BRANCH_UPPER"], 14, True)
        self.centred("Submitted by", 12, before=14, after=6)
        t = self.d.add_table(rows=2, cols=2); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, (m, e) in enumerate(zip(c["MEMBERS"], c["ENROLL"])):
            cell = t.cell(i // 2, i % 2); q = cell.paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.CENTER
            q.paragraph_format.line_spacing = 1.15
            r = q.add_run(m); r.bold = True; r.font.size = Pt(13); q.add_run().add_break(); q.add_run(f"Roll No. {e}")
        self.centred("Under the Supervision of", 12, before=14)
        self.centred(v["SUPERVISOR"], 14, True, before=4)
        self.centred(f"{v['DEPT_UPPER']}\n{v['UNIV_UPPER']}\n{v['CITY_UPPER']}\n{v['BATCH']}", 12, True, before=16)
        self.page_break()

        # certificate
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.add_run().add_picture(logo, width=Inches(1.0))
        self.fm_heading("CERTIFICATE")
        m = c["MEMBERS"]
        p = self.d.add_paragraph(); p.paragraph_format.first_line_indent = Inches(0.4); p.paragraph_format.line_spacing = 2.0
        for txt, b in (("We hereby certify that the work embodied in the dissertation report entitled ", False),
                       ("“" + v["TITLE_PLAIN"] + "”", True), (" by ", False), (m[0], True), (", ", False), (m[1], True),
                       (", ", False), (m[2], True), (" and ", False), (m[3], True),
                       (", in partial fulfillment of the requirements for the award of the degree of ", False),
                       (f"{v['DEGREE']} in {v['BRANCH']}", True),
                       (", is an authentic record of our own work carried out under the supervision of ", False),
                       (v["SUPERVISOR"], True), (f" during the session {v['SESSION']}.", False)):
            p.add_run(txt).bold = b
        t = self.d.add_table(rows=2, cols=2)
        for i, name in enumerate(m):
            q = t.cell(i // 2, i % 2).paragraphs[0]; q.paragraph_format.space_before = Pt(18)
            q.alignment = WD_ALIGN_PARAGRAPH.LEFT if i % 2 == 0 else WD_ALIGN_PARAGRAPH.RIGHT
            q.add_run(f"({name})").bold = True
        p = self.d.add_paragraph("This is to certify that the above statement made by the students is correct to the best of my knowledge.")
        p.paragraph_format.space_before = Pt(24); p.paragraph_format.line_spacing = 2.0
        t = self.d.add_table(rows=1, cols=2)
        for i, (who, role) in enumerate(((v["SUPERVISOR"], "Supervisor"), (v["HOD"], "Head of Department"))):
            q = t.cell(0, i).paragraphs[0]; q.paragraph_format.space_before = Pt(36); q.paragraph_format.line_spacing = 1.3
            q.alignment = WD_ALIGN_PARAGRAPH.LEFT if i == 0 else WD_ALIGN_PARAGRAPH.RIGHT
            q.add_run(f"({who})").bold = True; q.add_run().add_break(); q.add_run(role); q.add_run().add_break(); q.add_run("Date:")
        self.page_break()

        # abstract and acknowledgement come from front.html
        soup = BeautifulSoup(build.fill(open(os.path.join(HERE, "front.html"), encoding="utf-8").read(), v), "html.parser")
        for title in ("ABSTRACT", "ACKNOWLEDGEMENT"):
            h = next(x for x in soup.select(".fm-h") if x.get_text(strip=True) == title)
            self.fm_heading(title)
            for p in h.find_parent(class_="front").find_all("p"):
                ni = "ni" in (p.get("class") or [])
                self.para(p, indent=not ni, align=WD_ALIGN_PARAGRAPH.LEFT if ni else None)
            self.page_break()

        for title, instr in (("CONTENTS", 'TOC \\o "1-3" \\h \\z \\u'),
                             ("LIST OF TABLES", 'TOC \\h \\z \\t "Table Caption,1"'),
                             ("LIST OF FIGURES", 'TOC \\h \\z \\t "Figure Caption,1"')):
            self.fm_heading(title)
            p = self.d.add_paragraph(); p.paragraph_format.line_spacing = 1.15
            field(p, instr, "Right-click here and choose Update Field to build this list.")
            self.page_break()

    # ---------------- numbering pass (same rules as the PDF template)
    def number(self, soup):
        ch = sec = sub = nf = nt = ne = 0
        for el in soup.find_all(True):
            cls = el.get("class") or []
            if "chap" in cls:
                if not el.has_attr("data-unnumbered"):
                    ch += 1; sec = sub = nf = nt = ne = 0
                el["data-num"] = str(ch) if not el.has_attr("data-unnumbered") else ""
            elif el.name == "h2":
                sec += 1; sub = 0; el["data-num"] = f"{ch}.{sec}"
            elif el.name == "h3":
                sub += 1; el["data-num"] = f"{ch}.{sec}.{sub}"
            elif "fig" in cls:
                nf += 1; el["data-num"] = f"{ch}.{nf}"
            elif "tbl" in cls:
                nt += 1; el["data-num"] = f"{ch}.{nt}"
            elif "eq" in cls:
                ne += 1; el["data-num"] = f"{ch}.{ne}"
            else:
                continue
            if el.get("id"):
                self.refs[el["id"]] = el["data-num"]

    # ---------------- body
    def caption(self, style, label, num, cap):
        p = self.d.add_paragraph(style=style)
        r = p.add_run(f"{label} {num}: "); r.bold = True
        p.add_run(cap)
        return p

    def source(self, text):
        if text:
            self.d.add_paragraph(f"Source: {text}", style="Source Note")

    def figure(self, el):
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True; p.paragraph_format.space_before = Pt(6); p.paragraph_format.line_spacing = 1.0
        w = float(el.get("data-w") or 0.9)
        p.add_run().add_picture(os.path.join(HERE, el["data-src"]), width=Inches(TEXT_W * min(w, 1.0)))
        c = self.caption("Figure Caption", "Figure", el["data-num"], el.get("data-cap", ""))
        c.paragraph_format.keep_with_next = bool(el.get("data-from"))
        self.source(el.get("data-from"))

    def table(self, el):
        c = self.caption("Table Caption", "Table", el["data-num"], el.get("data-cap", ""))
        c.paragraph_format.keep_with_next = True; c.paragraph_format.space_after = Pt(4)
        rows = el.find_all("tr")
        ncol = max(sum(int(td.get("colspan", 1)) for td in r.find_all(["td", "th"])) for r in rows)
        t = self.d.add_table(rows=len(rows), cols=ncol); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, r in enumerate(rows):
            j = 0
            for td in r.find_all(["td", "th"]):
                span = int(td.get("colspan", 1))
                cell = t.cell(i, j)
                if span > 1:
                    cell = cell.merge(t.cell(i, j + span - 1))
                q = cell.paragraphs[0]; q.style = self.d.styles["Table Text"]
                k = next((a for a in (td.get("class") or []) if a in ALIGN), "c" if td.name == "th" else "l")
                q.alignment = ALIGN[k]
                self.inline(q, td, {"b": True} if td.name == "th" else {})
                j += span
            if r.find_parent("thead") is not None:
                repeat_header(t.rows[i])
            for cell in t.rows[i].cells:  # keep rows together with the caption where possible
                for q in cell.paragraphs:
                    q.paragraph_format.keep_with_next = i < len(rows) - 1 and len(rows) < 18
        set_cell_borders(t)
        self.source(el.get("data-from"))

    def equation(self, el):
        name = os.path.splitext(os.path.basename(el["data-src"]))[0]
        t = self.d.add_table(rows=1, cols=2); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.columns[0].width = t.cell(0, 0).width = Inches(TEXT_W - 0.7)
        t.columns[1].width = t.cell(0, 1).width = Inches(0.7)
        q = t.cell(0, 0).paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.CENTER; q.paragraph_format.line_spacing = 1.0
        q.add_run().add_picture(os.path.join(EQDIR, name + ".png"), width=Inches(min(self.eqw[name], TEXT_W - 0.8)))
        q = t.cell(0, 1).paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        q.add_run(f"({el['data-num']})")
        t.rows[0].cells[1].vertical_alignment = t.rows[0].cells[0].vertical_alignment = 1

    def chapter(self, el):
        sec = self.d.add_section(WD_SECTION.NEW_PAGE)
        for old in sec._sectPr.findall(qn("w:pgNumType")):  # copied from the previous section
            sec._sectPr.remove(old)
        if not self.started:
            page_number_footer(sec, "decimal"); self.started = True
        num = el["data-num"]
        title = el.get("data-title", "")
        title = title.title() if title.isupper() else title
        h = self.d.add_heading(f"Chapter {num}: {title}" if num else title, level=1)
        h.paragraph_format.space_before = Pt(36)

    def body(self, html):
        soup = BeautifulSoup(html, "html.parser")
        self.number(soup)
        self.started = False
        for el in self.blocks(soup):
            cls = el.get("class") or []
            if "chap" in cls:
                self.chapter(el)
            elif el.name in ("h2", "h3"):
                h = self.d.add_heading(level=2 if el.name == "h2" else 3)
                h.add_run(el["data-num"] + " ")
                self.inline(h, el)
            elif el.name == "h4":
                p = self.d.add_paragraph(); p.paragraph_format.keep_with_next = True
                p.paragraph_format.space_before = Pt(8)
                r = p.add_run(el.get_text(" ", strip=True)); r.bold = True
            elif "fig" in cls:
                self.figure(el)
            elif "tbl" in cls:
                self.table(el)
            elif "eq" in cls:
                self.equation(el)
            elif el.name == "p":
                if "bib" in cls:
                    p = self.d.add_paragraph(); pf = p.paragraph_format
                    pf.left_indent = Inches(0.45); pf.first_line_indent = Inches(-0.45); pf.line_spacing = 1.15
                    pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    bn = el.find(class_="bn"); p.add_run(bn.get_text() + " "); bn.extract()
                    self.inline(p, el)
                elif "item" in cls:
                    p = self.para(el, style="List Bullet", indent=False)
                elif "nitem" in cls:
                    p = self.d.add_paragraph(); pf = p.paragraph_format
                    pf.left_indent = Inches(0.35); pf.first_line_indent = Inches(-0.3)
                    self.inline(p, el)
                else:
                    self.para(el, indent="ni" not in cls)

    def blocks(self, soup):
        """Top-level blocks in document order (figures/tables are not descended into)."""
        out = []

        def walk(node):
            for ch in node.children:
                if not isinstance(ch, Tag):
                    continue
                cls = ch.get("class") or []
                if ch.name in ("p", "h2", "h3", "h4") or {"chap", "fig", "tbl", "eq"} & set(cls):
                    out.append(ch)
                else:
                    walk(ch)
        walk(soup)
        return out


def main():
    v = build.values()
    read = lambda f: open(os.path.join(HERE, f), encoding="utf-8").read()
    content = build.fill(read("content_1_3.html") + "\n" + read("content_4_6.html"), {**v, "SPLIT_ROWS": build.split_rows()})
    w = Writer()
    w.front(v)
    # front-matter pages numbered i, ii, ...
    page_number_footer(w.d.sections[0], "lowerRoman")
    w.body(content)
    out = os.path.join(HERE, "News_Catalog_Dissertation.docx")
    w.d.save(out)
    print("DOCX:", out, os.path.getsize(out))
    left = re.findall(r"\{\{\w+\}\}", content)
    print("unfilled placeholders:", sorted(set(left)) or "none")


if __name__ == "__main__":
    main()
