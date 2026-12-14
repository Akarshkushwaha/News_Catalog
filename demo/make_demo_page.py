"""Make a sample newspaper front page for testing PDF and photo uploads.

    .venv\\Scripts\\python demo\\make_demo_page.py

Writes three files in demo/ with the same five articles in a three-column layout:
  demo_newspaper.pdf        a PDF with a text layer (text is read directly)
  demo_newspaper_scan.pdf   the same page as a picture only (read with OCR)
  demo_newspaper.png        the same page as a photo (read with OCR)
The articles are made up for testing.
"""
import os

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, M, GAP = 595, 842, 36, 14          # A4 in points, margin, column gap
COL = (W - 2 * M - 2 * GAP) / 3
X = [M + i * (COL + GAP) for i in range(3)]
BODY, SERIF, SERIF_B = 9.5, "tiro", "tibo"

ARTICLES = [
    ("Ruling alliance wins state assembly election", 22, (0, 2), 118, 440, (
        "The ruling alliance won a clear majority in the state assembly election, taking 142 of the 243 seats, "
        "the Election Commission announced on Sunday. Turnout was 63 per cent, the highest in two decades. "
        "The chief minister thanked voters and promised to expand rural roads and the free ration scheme. "
        "Opposition leaders accepted the verdict but alleged that the model code of conduct had been violated "
        "in several districts and said they would file complaints with the commission. "
        "Counting began at eight in the morning under heavy security at 38 centres across the state. "
        "The alliance gained most in the northern districts, where the opposition had won comfortably five years ago. "
        "Political analysts said the welfare schemes and a divided opposition explained the result. "
        "The new cabinet is expected to be sworn in at the Raj Bhavan next week after the governor invites "
        "the alliance to form the government. The party's state president said the cabinet would include "
        "first-time legislators and more women ministers than before.")),
    ("India clinch series with six-wicket win", 16, (2, 3), 118, 440, (
        "India beat Australia by six wickets in the third one-day international in Pune on Friday to take an "
        "unassailable 2-0 lead in the three-match series. Chasing 287, the hosts reached the target with eleven "
        "balls to spare as the captain scored an unbeaten 104 off 98 balls. Earlier, the fast bowlers took three "
        "wickets in the first ten overs before the spinners slowed the scoring in the middle overs. "
        "The coach praised the fielding and said the team would rest senior players for the final match.")),
    ("Hospitals report sharp rise in dengue cases", 15, (0, 1), 472, 800, (
        "Hospitals in the city have reported a sharp rise in dengue cases after the monsoon, with more than "
        "1,200 patients admitted in the past three weeks. Doctors said most patients had high fever, joint pain "
        "and a low platelet count. The health department has started fogging drives and asked residents to "
        "remove stagnant water from coolers, pots and rooftops. Government hospitals have set aside special "
        "wards and blood banks have been told to keep enough platelets in stock. Officials urged people to see "
        "a doctor early and not to take painkillers without advice.")),
    ("University announces new scholarship scheme", 15, (1, 2), 472, 800, (
        "The state university has announced a new scholarship scheme for students from low-income families. "
        "Undergraduate and postgraduate students whose family income is below three lakh rupees a year will "
        "receive full tuition fee waivers and a monthly stipend. The vice-chancellor said about 5,000 students "
        "would benefit in the first year. Applications open next month on the university portal, and students "
        "must upload their marksheets, income certificates and admission letters. The scheme also covers hostel "
        "fees for students from rural areas.")),
    ("Blockbuster film breaks opening day record", 15, (2, 3), 472, 800, (
        "The much-awaited action film starring a leading superstar has broken the opening day box office record, "
        "collecting 75 crore rupees across the country on its first day. Trade analysts said the film opened on "
        "more than 6,000 screens and had strong advance bookings in both single screens and multiplexes. "
        "Critics praised the music, the action sequences and the performances of the lead pair. The producers "
        "said the director had already started work on a sequel, to be released during the festival season next year.")),
]


def build_pdf(path):
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    name = "THE DAILY CHRONICLE"
    page.insert_text(((W - pymupdf.get_text_length(name, fontname=SERIF_B, fontsize=30)) / 2, M + 36), name, fontsize=30, fontname=SERIF_B)
    page.insert_textbox(pymupdf.Rect(M, M + 50, W - M, M + 64), "Monday, 14 December 2026    |    New Delhi    |    Price 5 rupees",
                        fontsize=8, fontname=SERIF, align=1)
    page.draw_line((M, M + 70), (W - M, M + 70), width=1.2)
    page.draw_line((M, 458), (W - M, 458), width=0.6)
    for title, hsize, (c0, c1), top, bottom, text in ARTICLES:
        x0, x1 = X[c0], X[c1 - 1] + COL
        hrect = pymupdf.Rect(x0, top, x1, top + 100)
        rc = page.insert_textbox(hrect, title, fontsize=hsize, fontname=SERIF_B)
        used = hrect.height - rc  # rc = height left over
        y = hrect.y0 + used + 6
        cols = list(range(c0, c1))
        if len(cols) == 1:
            boxes = [text]
        else:  # split the body evenly over the columns at a word boundary
            words = text.split()
            per = -(-len(words) // len(cols))
            boxes = [" ".join(words[i:i + per]) for i in range(0, len(words), per)]
        for c, body in zip(cols, boxes):
            rc = page.insert_textbox(pymupdf.Rect(X[c], y, X[c] + COL, bottom), body, fontsize=BODY, fontname=SERIF, align=3)
            if rc < 0:
                raise SystemExit(f"Article '{title}' does not fit its box.")
    page.insert_textbox(pymupdf.Rect(M, H - M - 10, W - M, H - M + 4), "Printed and published for testing the News Catalog.",
                        fontsize=7, fontname=SERIF, align=1)
    doc.save(path)
    return doc


def main():
    pdf = os.path.join(HERE, "demo_newspaper.pdf")
    doc = build_pdf(pdf)
    pix = doc[0].get_pixmap(dpi=200)
    pix.save(os.path.join(HERE, "demo_newspaper.png"))
    scan = pymupdf.open()
    p = scan.new_page(width=W, height=H)
    p.insert_image(p.rect, stream=pix.tobytes("jpeg", jpg_quality=80))  # JPEG keeps the scan small
    scan.save(os.path.join(HERE, "demo_newspaper_scan.pdf"))
    print("Wrote demo_newspaper.pdf, demo_newspaper_scan.pdf and demo_newspaper.png in demo/")


if __name__ == "__main__":
    main()
