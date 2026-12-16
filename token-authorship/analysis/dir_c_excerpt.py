#!/usr/bin/env python3
"""Draw the token authorship of dir.c lines 2409-2416 (Figure 1.1) and print the
per-author counts of Table 1.1.

Each token of the excerpt, taken from the union dataset, is drawn over the source text of
the pinned commit in the color of the person the dataset attributes it to. The figure goes
to figures/figure-1-1.png and figures/figure-1-1.pdf next to this script.
"""

import subprocess
from collections import Counter
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
OUT = HERE / "figures"
DATASET = WORKSPACE / "cregit-files-git-c-sh" / "git-dataset.parquet"
REPO = WORKSPACE / "git-pinned.git"
COMMIT = "18e66859d87fb4b76599f73460b54f0848c76b16"
FILE = "dir.c"
FIRST, LAST, FOCUS = 2409, 2416, 2416
TAB = 8

# The dataset stores names in lower case without accents; show the usual form.
DISPLAY = {
    "nguyen thai ngoc duy": "Nguyễn Thái Ngọc Duy",
    "rene scharfe": "René Scharfe",
    "johannes schindelin": "Johannes Schindelin",
    "david turner": "David Turner",
    "jameson miller": "Jameson Miller",
    "antoine pelisse": "Antoine Pelisse",
    "brandon williams": "Brandon Williams",
    "linus torvalds": "Linus Torvalds",
    "junio c hamano": "Junio C Hamano",
    "karsten blees": "Karsten Blees",
}

# Dark, distinct text colors on white, in the spirit of the cregit web views.
# Neighboring tokens of line 2416 get clearly different hues.
COLORS = {
    "nguyen thai ngoc duy": "#c2185b",
    "linus torvalds": "#00838f",
    "rene scharfe": "#2e7d32",
    "brandon williams": "#6a1b9a",
    "johannes schindelin": "#1565c0",
    "junio c hamano": "#d50000",
    "antoine pelisse": "#9a7d0a",
    "david turner": "#6d4c41",
    "jameson miller": "#ef6c00",
    "karsten blees": "#37474f",
}


def source_lines():
    text = subprocess.run(["git", "-C", str(REPO), "show", f"{COMMIT}:{FILE}"],
                          check=True, capture_output=True, text=True).stdout
    lines = text.split("\n")[FIRST - 1:LAST]
    # Drop the one tab every line shares, then expand the rest.
    return [line[1:].expandtabs(TAB) for line in lines]


def tokens():
    return duckdb.sql(f"""
        SELECT source_line, token_value, person_name
        FROM read_parquet('{DATASET}')
        WHERE file_path = '{FILE}' AND source_line BETWEEN {FIRST} AND {LAST}
          AND is_structural = 0
        ORDER BY token_index
    """).fetchall()


def spans(lines, toks):
    """Map each token to (row, start column, end column, author)."""
    result, cursor = [], {}
    for line_no, value, person in toks:
        if value.startswith("/*"):
            # A block comment is one token spanning several lines: cover the
            # text of every line from its first line to the closing "*/".
            row = line_no - FIRST
            while True:
                text = lines[row]
                start = len(text) - len(text.lstrip())
                result.append((row, start, len(text), person))
                if text.rstrip().endswith("*/"):
                    break
                row += 1
            continue
        row = line_no - FIRST
        start = lines[row].index(value, cursor.get(row, 0))
        cursor[row] = start + len(value)
        result.append((row, start, start + len(value), person))
    return result


def main():
    lines = source_lines()
    toks = tokens()
    marks = spans(lines, toks)
    focus_row = FOCUS - FIRST

    in_focus = Counter(p for l, _, p in toks if l == FOCUS)
    in_excerpt = Counter(p for _, _, p in toks)
    authors = sorted(in_excerpt, key=lambda p: (-in_focus[p], -in_excerpt[p], p))

    size = 10                      # font size in points
    cw = 0.6021 * size             # DejaVu Sans Mono advance width
    lh = 1.6 * size                # line height
    gutter = 7 * cw                # line numbers
    code_w = gutter + max(len(l) for l in lines) * cw
    code_h = (len(lines) + 0.5) * lh
    w, h = code_w + 2 * cw, code_h

    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    fig = plt.figure(figsize=(w / 72, h / 72))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, w), ylim=(0, h))
    ax.axis("off")
    mono = {"family": "DejaVu Sans Mono", "fontsize": size}

    def y_of(row):
        return h - (row + 0.9) * lh

    ax.add_patch(Rectangle((0.5 * cw, y_of(focus_row) - 0.5 * lh), w - cw, lh,
                           facecolor="#f1f1f1", edgecolor="none"))
    for row in range(len(lines)):
        bold = row == focus_row
        ax.text(gutter - 1.5 * cw, y_of(row), str(FIRST + row), ha="right",
                va="center", color="black" if bold else "#9e9e9e",
                fontweight="bold" if bold else "normal", **mono)
    covered = {row: set() for row in range(len(lines))}
    for row, start, end, person in marks:
        ax.text(gutter + start * cw, y_of(row), lines[row][start:end],
                ha="left", va="center", color=COLORS[person], fontweight="bold",
                **mono)
        covered[row].update(range(start, end))
    for row, text in enumerate(lines):
        missing = [i for i, ch in enumerate(text) if not ch.isspace()
                   and i not in covered[row]]
        assert not missing, f"untokenized text on line {FIRST + row}"

    fig.savefig(OUT / "figure-1-1.png", dpi=300, facecolor="white")
    fig.savefig(OUT / "figure-1-1.pdf", facecolor="white")

    # The table with these counts lives in the text (Table 1.1), with the
    # author names in the same colors.
    total_focus, total_excerpt = sum(in_focus.values()), sum(in_excerpt.values())
    print(f"line {FOCUS}: {total_focus} tokens, {len(in_focus)} authors; "
          f"excerpt: {total_excerpt} tokens, {len(in_excerpt)} authors")
    for p in authors:
        share = f" ({in_focus[p] / total_focus:.0%})" if in_focus[p] else ""
        print(f"  {DISPLAY[p]:24} {COLORS[p]}  {in_focus[p]}{share:7} {in_excerpt[p]:3}")


if __name__ == "__main__":
    main()
