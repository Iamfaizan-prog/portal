#!/usr/bin/env python3
"""
Clean MCQ study-PDF generator.

Run inside PORTAL/data:   python make_mcq_pdfs.py

For every subject and topic it writes two PDFs into ./pdfs/
    <name>_practice.pdf       questions only
    <name>_key_explained.pdf  same layout, correct option highlighted + explanation

Design: one calm black-on-white theme, one muted accent, no IDs, no palettes,
no metadata. Options are listed A-D, one per line (or 2x2 when they are short).
"""
import html
import json
import re
from collections import defaultdict
from pathlib import Path

from weasyprint import HTML

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "pdfs"

ACCENT = "#1F3A5F"      # muted navy
INK = "#1A1A1A"
MUTED = "#6B6B6B"
RULE = "#D9D9D9"
CORRECT_BG = "#E8F3EC"
CORRECT_FG = "#14532D"

# Questions that are not real MCQs (e.g. honesty pledges) are dropped.
JUNK_PATTERNS = ("i swear by", "will not use any source of copy")

SHORT_OPTION_LEN = 30   # if every option is shorter than this -> 2x2 layout


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def esc(s) -> str:
    return html.escape(str(s if s is not None else "").strip())


def slugify(name: str) -> str:
    clean = re.sub(r"[^\w\s-]", "", (name or "Unclassified").strip())
    clean = re.sub(r"[-\s]+", "_", clean)
    return clean or "Unclassified"


def strip_prefix(opt: str) -> str:
    return re.sub(r"^[A-Fa-f][.)]\s*", "", (opt or "").strip())


def is_correct(opt_raw: str, correct_raw: str, index: int = -1) -> bool:
    o, c = (opt_raw or "").strip(), (correct_raw or "").strip()
    if not o or not c:
        return False
    # answer given as a bare letter ("B" / "b." / "(B)") -> match by position
    m = re.fullmatch(r"\(?([A-Fa-f])[.)]?", c)
    if m and index >= 0:
        return "ABCDEF".index(m.group(1).upper()) == index
    if o.lower() == c.lower():
        return True
    if strip_prefix(o).lower() == strip_prefix(c).lower() and strip_prefix(o):
        return True
    if len(c) == 1 and c.isalpha():
        return o[:1].lower() == c.lower()
    return False


def norm(s: str) -> str:
    return re.sub(r"\W+", " ", (s or "").lower()).strip()


def clean_items(items: list[dict]) -> list[dict]:
    """Drop junk and exact duplicate questions (same text + same options)."""
    seen, out = set(), []
    for q in items:
        text = str(q.get("question", ""))
        if any(p in text.lower() for p in JUNK_PATTERNS):
            continue
        key = (norm(text), tuple(sorted(norm(strip_prefix(str(o))) for o in (q.get("options") or []))))
        if key in seen:
            continue
        seen.add(key)
        out.append(q)
    return out


# ----------------------------------------------------------------------------
# rendering
# ----------------------------------------------------------------------------
def render_question(n: int, q: dict, show_answers: bool) -> str:
    stem = esc(q.get("question"))
    correct_raw = str(q.get("correct_answer", "")).strip()
    options = [str(o) for o in (q.get("options") or [])]
    texts = [strip_prefix(o) for o in options]
    compact = bool(texts) and all(len(t) <= SHORT_OPTION_LEN for t in texts)

    labels = "ABCDEF"
    opts, matched = [], False
    for i, raw in enumerate(options):
        ok = show_answers and is_correct(raw, correct_raw, i)
        matched = matched or ok
        cls = "opt" + (" correct" if ok else "")
        mark = '<span class="tick"> &#10003;</span>' if ok else ""
        lbl = labels[i] if i < len(labels) else str(i + 1)
        opts.append(
            f'<li class="{cls}"><span class="k">{lbl}.</span>'
            f'<span class="v">{esc(texts[i])}{mark}</span></li>'
        )

    extra = ""
    if show_answers:
        if correct_raw and not matched:
            extra += f'<div class="answer"><b>Answer:</b> {esc(correct_raw)}</div>'
        expl = str(q.get("explanation", "")).strip()
        if expl:
            extra += f'<div class="expl"><b>Explanation.</b> {esc(expl)}</div>'

    layout = "opts compact" if compact else "opts"
    return (
        f'<section class="q"><div class="stem"><span class="n">{n}.</span>'
        f'<span class="t">{stem}</span></div>'
        f'<ul class="{layout}">{"".join(opts)}</ul>{extra}</section>'
    )


def render_html(title: str, items: list[dict], show_answers: bool, grouped: bool) -> str:
    mode = "Answer Key" if show_answers else "Practice"
    parts, n = [], 0

    if grouped:
        by_topic = defaultdict(list)
        for q in items:
            by_topic[str(q.get("topic") or "General").strip()].append(q)
        for topic, qs in sorted(by_topic.items()):
            parts.append(f'<h2>{esc(topic)}</h2>')
            for q in qs:
                n += 1
                parts.append(render_question(n, q, show_answers))
    else:
        for q in items:
            n += 1
            parts.append(render_question(n, q, show_answers))

    footer_label = html.escape(f"{title} \u2013 {mode}", quote=True).replace("\\", "\\\\")

    css = f"""
    @page {{
      size: A4;
      margin: 20mm 18mm 20mm 18mm;
      @bottom-left  {{ content: "{footer_label}"; font: 8pt 'DejaVu Sans', sans-serif; color: {MUTED}; }}
      @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font: 8pt 'DejaVu Sans', sans-serif; color: {MUTED}; }}
    }}
    html {{ font-family: 'DejaVu Sans', 'Liberation Sans', Arial, sans-serif; color: {INK}; }}
    body {{ font-size: 10.5pt; line-height: 1.5; margin: 0; }}

    header {{ border-bottom: 2px solid {ACCENT}; padding-bottom: 8pt; margin-bottom: 14pt; }}
    header h1 {{ font-family: 'DejaVu Serif', Georgia, serif; font-size: 20pt; margin: 0 0 3pt 0; color: {ACCENT}; }}
    header .sub {{ font-size: 9pt; color: {MUTED}; }}

    h2 {{ font-family: 'DejaVu Serif', Georgia, serif; font-size: 12.5pt; color: {ACCENT};
          margin: 20pt 0 8pt 0; padding-bottom: 3pt; border-bottom: 1px solid {RULE};
          break-after: avoid; page-break-after: avoid; }}

    .q {{ margin: 0 0 13pt 0; break-inside: avoid; page-break-inside: avoid; }}
    .stem {{ display: table; width: 100%; margin-bottom: 4pt; font-weight: 600; }}
    .stem .n {{ display: table-cell; width: 26pt; color: {ACCENT}; }}
    .stem .t {{ display: table-cell; }}

    ul.opts {{ list-style: none; margin: 0 0 0 26pt; padding: 0; }}
    .opt {{ margin: 1.5pt 0; padding: 1.5pt 6pt 1.5pt 0; }}
    .opt {{ display: table; width: 100%; }}
    .opt .k {{ display: table-cell; width: 16pt; color: {MUTED}; }}
    .opt .v {{ display: table-cell; }}

    ul.opts.compact::after {{ content: ""; display: block; clear: both; }}
    ul.opts.compact .opt {{ float: left; width: 48%; box-sizing: border-box; display: table; }}
    ul.opts.compact .opt:nth-child(odd) {{ clear: left; }}

    .opt.correct {{ background: {CORRECT_BG}; color: {CORRECT_FG}; font-weight: 700;
                    padding-left: 5pt; margin-left: -5pt; border-radius: 2pt; }}
    .opt.correct .k {{ color: {CORRECT_FG}; }}
    ul.opts.compact .opt.correct {{ margin-left: 0; }}

    .answer {{ margin: 5pt 0 0 26pt; color: {CORRECT_FG}; font-size: 9.5pt; }}
    .expl {{ margin: 6pt 0 0 26pt; padding-left: 8pt; border-left: 2px solid {RULE};
             font-size: 9.5pt; color: #444; line-height: 1.45; }}
    """

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{esc(title)} - {mode}</title>
<style>{css}</style></head>
<body>
<header><h1>{esc(title)}</h1>
<div class="sub">{mode} &middot; {n} questions</div></header>
{''.join(parts)}
</body></html>"""


def write_pair(stem: Path, title: str, items: list[dict], grouped: bool):
    stem.parent.mkdir(parents=True, exist_ok=True)
    for suffix, show in (("_practice.pdf", False), ("_key_explained.pdf", True)):
        out = stem.parent / f"{stem.name}{suffix}"
        HTML(string=render_html(title, items, show, grouped)).write_pdf(out)


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def main():
    by_subject = defaultdict(list)
    for p in sorted(BASE_DIR.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        default_subj = p.stem.replace("_questions", "").replace("___", " & ").replace("_", " ")
        for row in data:
            if isinstance(row, dict):
                by_subject[str(row.get("subject") or default_subj).strip()].append(row)

    for subj, items in sorted(by_subject.items()):
        items = clean_items(items)
        slug = slugify(subj)

        # whole subject: grouped under topic headings
        write_pair(OUT_DIR / "by_subject" / slug, subj, items, grouped=True)
        print(f"[Subject] {subj}: {len(items)} MCQs")

        by_topic = defaultdict(list)
        for row in items:
            by_topic[str(row.get("topic") or "Unclassified").strip()].append(row)

        for topic, t_items in sorted(by_topic.items()):
            write_pair(OUT_DIR / "by_topic" / slug / slugify(topic), topic, t_items, grouped=False)
            print(f"  [Topic] {topic}: {len(t_items)} MCQs")

    print(f"\nDone. PDFs saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
