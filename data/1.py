#!/usr/bin/env python3
"""
Clean MCQ study-PDF generator.

Run inside PORTAL/data:   python make_mcq_pdfs.py

For every subject and topic it writes two PDFs into ./pdfs/
    <name>_practice.pdf       questions only
    <name>_key_explained.pdf  same layout, correct option highlighted + explanation

Design: each question sits in its own card, a colored header band, topic bars,
numbered badges and lettered option chips. Colors are derived from the file name,
so every PDF gets its own hue (same file -> same colors on every run).
"""
import colorsys
import hashlib
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from weasyprint import HTML

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "pdfs"

INK = "#1B1F27"
MUTED = "#5F6672"
CORRECT_BG = "#DDF3E4"
CORRECT_FG = "#14532D"
CORRECT_EDGE = "#3FA564"


def _hex(h, s_, l_):
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l_, s_)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def make_palette(seed: str) -> dict:
    """Deterministic, tasteful palette from the file name: same file -> same
    colors, different files -> different hues. Greens are skipped so the accent
    never gets confused with the 'correct answer' green, and olive/yellow is skipped."""
    n = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
    h = n % 225
    h = h if h < 35 else h + 135         # skip hues 35-170 (muddy olive/yellow + green)
    sat = 0.50 + (n >> 8) % 15 / 100     # 0.50-0.64
    return {
        "deep":   _hex(h, sat, 0.26),    # header band, number badges
        "accent": _hex(h, sat, 0.38),    # headings, option letters
        "mid":    _hex(h, sat * 0.8, 0.62),
        "border": _hex(h, 0.35, 0.82),
        "soft":   _hex(h, 0.55, 0.95),   # card background
        "tint":   _hex(h, 0.60, 0.90),   # letter badges
    }


# Questions that are not real MCQs (e.g. honesty pledges) are dropped.
JUNK_PATTERNS = ("i swear by", "will not use any source of copy")

SHORT_OPTION_LEN = 30   # if every option is shorter than this -> 2x2 layout


# Subject names that mean the same thing but are spelled differently.
SUBJECT_ALIASES = {
    "miscellaneous & unclassified": "Miscellaneous",
}


def name_key(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def build_canon(values) -> dict:
    """Map every case/spacing variant of a name to one display name.
    Prefers the most common variant that is not ALL CAPS."""
    variants = defaultdict(Counter)
    for v in values:
        clean = re.sub(r"\s+", " ", str(v or "")).strip()
        if clean:
            variants[name_key(clean)][clean] += 1
    canon = {}
    for key, counter in variants.items():
        nice = [(c, v) for v, c in counter.items() if not v.isupper()]
        if nice:
            best = max(nice)[1]
        else:
            best = counter.most_common(1)[0][0].title()
        canon[key] = best.title() if best.islower() else best
    return canon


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
            f'<li class="{cls}"><span class="k"><b>{lbl}</b></span>'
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
        f'<section class="q"><div class="stem"><span class="n"><b>{n}</b></span>'
        f'<span class="t">{stem}</span></div>'
        f'<ul class="{layout}">{"".join(opts)}</ul>{extra}</section>'
    )


def render_html(title: str, items: list[dict], show_answers: bool, grouped: bool, pal: dict) -> str:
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
      margin: 16mm 15mm 18mm 15mm;
      @bottom-left  {{ content: "{footer_label}"; font: 8pt 'DejaVu Sans', sans-serif; color: {MUTED}; }}
      @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font: 8pt 'DejaVu Sans', sans-serif; color: {MUTED}; }}
    }}
    html {{ font-family: 'DejaVu Sans', 'Liberation Sans', Arial, sans-serif; color: {INK}; }}
    body {{ font-size: 10pt; line-height: 1.45; margin: 0; }}

    header {{ background: {pal['deep']}; color: #fff; border-radius: 8pt;
              padding: 16pt 18pt 14pt 18pt; margin-bottom: 14pt;
              border-bottom: 4pt solid {pal['mid']}; }}
    header h1 {{ font-family: 'DejaVu Serif', Georgia, serif; font-size: 22pt; margin: 0 0 4pt 0; color: #fff; }}
    header .sub {{ font-size: 9pt; color: {pal['tint']}; letter-spacing: 0.3pt; }}

    h2 {{ background: {pal['tint']}; color: {pal['deep']}; border-left: 5pt solid {pal['accent']};
          font-family: 'DejaVu Serif', Georgia, serif; font-size: 12pt;
          margin: 18pt 0 9pt 0; padding: 6pt 10pt; border-radius: 0 5pt 5pt 0;
          break-after: avoid; page-break-after: avoid; }}

    .q {{ background: {pal['soft']}; border: 1pt solid {pal['border']}; border-left: 4pt solid {pal['accent']};
          border-radius: 6pt; padding: 9pt 12pt 8pt 10pt; margin: 0 0 10pt 0;
          break-inside: avoid; page-break-inside: avoid; }}
    .stem {{ display: table; width: 100%; margin-bottom: 6pt; }}
    .stem .n {{ display: table-cell; width: 32pt; padding-right: 8pt; vertical-align: top; }}
    .stem .n b {{ display: inline-block; min-width: 22pt; text-align: center; background: {pal['deep']};
                  color: #fff; font-size: 9pt; padding: 2pt 4pt; border-radius: 4pt; }}
    .stem .t {{ display: table-cell; font-weight: 700; font-size: 10.3pt; padding-top: 1pt; }}

    ul.opts {{ list-style: none; margin: 0 0 0 32pt; padding: 0; }}
    .opt {{ display: table; width: 100%; box-sizing: border-box; margin: 2pt 0; padding: 2.5pt 6pt 2.5pt 4pt;
            background: #fff; border: 0.75pt solid {pal['border']}; border-radius: 4pt; }}
    .opt .k {{ display: table-cell; width: 20pt; vertical-align: top; }}
    .opt .k b {{ display: inline-block; width: 14pt; height: 14pt; line-height: 14pt; text-align: center;
                 background: {pal['tint']}; color: {pal['deep']}; border-radius: 7pt; font-size: 8pt; }}
    .opt .v {{ display: table-cell; vertical-align: top; padding-top: 0.5pt; }}

    ul.opts.compact::after {{ content: ""; display: block; clear: both; }}
    ul.opts.compact .opt {{ float: left; width: 48.5%; margin-right: 1.5%; }}
    ul.opts.compact .opt:nth-child(odd) {{ clear: left; }}

    .opt.correct {{ background: {CORRECT_BG}; border: 1pt solid {CORRECT_EDGE}; color: {CORRECT_FG}; font-weight: 700; }}
    .opt.correct .k b {{ background: {CORRECT_EDGE}; color: #fff; }}

    .answer {{ margin: 6pt 0 0 32pt; color: {CORRECT_FG}; font-size: 9.5pt; }}
    .expl {{ margin: 7pt 0 0 32pt; padding: 5pt 9pt; background: #fff; border-left: 3pt solid {pal['mid']};
             border-radius: 0 4pt 4pt 0; font-size: 9.3pt; color: #3B424D; line-height: 1.45; }}
    .expl b {{ color: {pal['deep']}; }}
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
    pal = make_palette(str(stem.relative_to(OUT_DIR)))   # practice + key share colors
    for suffix, show in (("_practice.pdf", False), ("_key_explained.pdf", True)):
        out = stem.parent / f"{stem.name}{suffix}"
        HTML(string=render_html(title, items, show, grouped, pal)).write_pdf(out)


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def main():
    rows = []
    for p in sorted(BASE_DIR.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        default_subj = p.stem.replace("_questions", "").replace("___", " & ").replace("_", " ")
        for row in data:
            if isinstance(row, dict):
                row = dict(row)
                row["subject"] = str(row.get("subject") or default_subj)
                row["topic"] = str(row.get("topic") or "Unclassified")
                rows.append(row)

    # merge BIOLOGY / Biology / biology -> one name (same for topics)
    subj_canon = build_canon(r["subject"] for r in rows)
    for r in rows:
        k = name_key(r["subject"])
        k = name_key(SUBJECT_ALIASES.get(k, k))
        subj_canon.setdefault(k, SUBJECT_ALIASES.get(name_key(r["subject"]), r["subject"]))
        r["subject"] = subj_canon[k]
    topic_canon = build_canon(r["topic"] for r in rows)
    for r in rows:
        r["topic"] = topic_canon[name_key(r["topic"])]

    by_subject = defaultdict(list)
    for r in rows:
        by_subject[r["subject"]].append(r)

    for subj, items in sorted(by_subject.items()):
        items = clean_items(items)
        slug = slugify(subj)

        write_pair(OUT_DIR / "by_subject" / slug, subj, items, grouped=True)
        print(f"[Subject] {subj}: {len(items)} MCQs")

        by_topic = defaultdict(list)
        for row in items:
            by_topic[row["topic"]].append(row)

        for topic, t_items in sorted(by_topic.items()):
            write_pair(OUT_DIR / "by_topic" / slug / slugify(topic), topic, t_items, grouped=False)
            print(f"  [Topic] {topic}: {len(t_items)} MCQs")

    print(f"\nDone. PDFs saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
