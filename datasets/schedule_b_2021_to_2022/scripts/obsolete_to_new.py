"""Read Census's Schedule B 'obsolete to new' PDF into a CSV of its printed lines.

Run by the Protocol's `extract` step (op: uv@1), which pins this file's SHA-256 and the
exact versions of pdfplumber and its dependencies.

Layout only, no judgement. Every printed line becomes one record, and a table line's
words are assigned to columns by where that page's own column header puts them. What is
a pairing, which footnote means what, and what to refuse are decided by models/load.sql,
which reads the CSV; so a line this script does not understand is written out as it is
for the SQL to refuse, never dropped.

Records (`kind`):
  heading   the first printed line of every page (date printed, title, page number)
  note      any other line of a page with no column header (the disclaimers)
  footnote  a numbered line under FOOTNOTES: on such a page: `footnote` and `text`
  columns   a page's column header, its lines joined, in `text`
  row       a line under a column header: `seq` numbers these lines through the whole
            file in print order; `footnote`, `obsolete_code`, `new_code`, `description`,
            `uq1` and `uq2` are its cells, and `text` the whole line

Usage: obsolete_to_new.py <in.pdf> <out.csv>
"""
import csv
import re
import sys

import pdfplumber

CODE = re.compile(r"^[0-9]{10}$")
FOOTNOTE = re.compile(r"^[0-9]{1,2}$")
LEGEND = re.compile(r"^([0-9]{1,2})\.\s*(.*)$")
# The words a column header's units heading starts with, across Census's layouts:
# UQ1 (2022), UOM 1 (2023 on), AUQ1 (2026's repeat of the table with short descriptions).
UNITS = ("UQ1", "UOM", "AUQ1")
# A unit of quantity can sit up to this many points left of its heading: Census right
# aligns some, so KG prints left of UOM's U. Descriptions stop well short of it.
UNITS_MARGIN = 40
FIELDS = ["kind", "page", "seq", "footnote", "obsolete_code", "new_code",
          "description", "uq1", "uq2", "text"]


def printed_lines(page):
    """The page's words grouped into printed lines, top to bottom, each left to right."""
    by_top = {}
    for w in page.extract_words(keep_blank_chars=False, use_text_flow=False):
        by_top.setdefault(round(w["top"]), []).append(w)
    lines = []
    for top in sorted(by_top):
        # Words of one printed line can differ in `top` by a point or two.
        if lines and top - lines[-1][0] <= 2:
            lines[-1][1].extend(by_top[top])
        else:
            lines.append([top, list(by_top[top])])
    return [sorted(ws, key=lambda w: w["x0"]) for _, ws in lines]


def joined(ws):
    return " ".join(w["text"] for w in ws)


def column_header(lines):
    """Find the column header: the line holding OBSOLETE and the header lines around it.

    Returns (first, last, anchors), the header's first and last line indexes and the
    x of OBSOLETE, NEW and the units heading, or None for a page with no table.
    """
    for i, ws in enumerate(lines):
        if i == 0 or "OBSOLETE" not in [w["text"] for w in ws]:
            continue
        first, last = i, i
        # Census's two-line headers: FOOT- above (2023 on), or the second line below (2022).
        if i - 1 >= 1 and joined(lines[i - 1]).rstrip("-") == "FOOT":
            first = i - 1
        if i + 1 < len(lines) and not any(CODE.match(w["text"]) for w in lines[i + 1]) \
                and any(w["text"] in ("NOTES", "SCHEDULE", "DESCRIPTION") + UNITS for w in lines[i + 1]):
            last = i + 1
        words = [w for line in lines[first:last + 1] for w in line]
        xs = {}
        for w in words:
            xs.setdefault(w["text"], w["x0"])
        if "NEW" not in xs:
            raise SystemExit(f"page column header has OBSOLETE but no NEW: {joined(words)}")
        units = [w["x0"] for w in words if w["text"] in UNITS]
        if not units:
            raise SystemExit(f"page column header has no units heading ({', '.join(UNITS)}): {joined(words)}")
        return first, last, {"obsolete": xs["OBSOLETE"], "new": xs["NEW"], "units": min(units)}
    return None


def table_line(ws, anchors):
    rec = {}
    rest = list(ws)
    if rest and FOOTNOTE.match(rest[0]["text"]) and rest[0]["x1"] < anchors["obsolete"]:
        rec["footnote"] = rest.pop(0)["text"]
    if rest and CODE.match(rest[0]["text"]):
        w = rest.pop(0)
        nearer_new = abs(w["x0"] - anchors["new"]) < abs(w["x0"] - anchors["obsolete"])
        rec["new_code" if nearer_new else "obsolete_code"] = w["text"]
    edge = anchors["units"] - UNITS_MARGIN
    desc = [w for w in rest if w["x0"] < edge]
    units = [w for w in rest if w["x0"] >= edge]
    if desc:
        rec["description"] = joined(desc)
    for key, w in zip(("uq1", "uq2"), units):
        rec[key] = w["text"]
    if len(units) > 2:
        # More than two words where the units print: keep every word in `description`
        # as well, so the line is visibly wrong and load.sql refuses it.
        rec["description"] = joined(rest)
    return rec


def main(src, out):
    records = []
    seq = 0
    with pdfplumber.open(src) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            lines = printed_lines(page)
            if not lines:
                continue
            records.append({"kind": "heading", "page": pno, "text": joined(lines[0])})
            found = column_header(lines)
            if found is None:
                in_legend = False
                for ws in lines[1:]:
                    text = joined(ws)
                    legend = LEGEND.match(text)
                    if text.rstrip(":") == "FOOTNOTES":
                        in_legend = True
                    elif in_legend and legend:
                        records.append({"kind": "footnote", "page": pno,
                                        "footnote": legend.group(1), "text": legend.group(2)})
                    else:
                        records.append({"kind": "note", "page": pno, "text": text})
                continue
            first, last, anchors = found
            for ws in lines[1:first]:
                records.append({"kind": "note", "page": pno, "text": joined(ws)})
            records.append({"kind": "columns", "page": pno,
                            "text": joined([w for line in lines[first:last + 1] for w in line])})
            for ws in lines[last + 1:]:
                seq += 1
                rec = table_line(ws, anchors)
                rec.update({"kind": "row", "page": pno, "seq": seq, "text": joined(ws)})
                records.append(rec)
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for rec in records:
            writer.writerow({k: rec.get(k) for k in FIELDS})


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: obsolete_to_new.py <in.pdf> <out.csv>")
    main(sys.argv[1], sys.argv[2])
