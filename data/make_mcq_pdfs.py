#!/usr/bin/env python3
import hashlib
import html
import json
import re
from collections import defaultdict
from pathlib import Path
from weasyprint import HTML

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "pdfs"

# Curated, high-legibility editorial palettes (low eye strain, distinct per PDF)
PALETTES = [
    {
        "name": "Obsidian & Amber",
        "accent": "#B45309",
        "accent_soft": "#FEF3C7",
        "accent_border": "#F59E0B",
        "ink": "#1C1917",
        "muted": "#57534E",
        "rule": "#E7E5E4",
        "correct_bg": "#ECFDF5",
        "correct_fg": "#065F46",
        "correct_border": "#10B981",
        "exp_bg": "#FAFAF9",
    },
    {
        "name": "Deep Teal & Copper",
        "accent": "#0F766E",
        "accent_soft": "#CCFBF1",
        "accent_border": "#14B8A6",
        "ink": "#132A2E",
        "muted": "#4B6368",
        "rule": "#DCE6E8",
        "correct_bg": "#F0FDF4",
        "correct_fg": "#166534",
        "correct_border": "#22C55E",
        "exp_bg": "#F8FAFC",
    },
    {
        "name": "Royal Indigo & Rose",
        "accent": "#4338CA",
        "accent_soft": "#E0E7FF",
        "accent_border": "#6366F1",
        "ink": "#1E1B4B",
        "muted": "#4C4975",
        "rule": "#E2E0F0",
        "correct_bg": "#ECFDF5",
        "correct_fg": "#065F46",
        "correct_border": "#10B981",
        "exp_bg": "#FAFAFF",
    },
    {
        "name": "Burgundy & Ochre",
        "accent": "#9F1239",
        "accent_soft": "#FFE4E6",
        "accent_border": "#F43F5E",
        "ink": "#27141A",
        "muted": "#664C54",
        "rule": "#EADCE0",
        "correct_bg": "#ECFDF5",
        "correct_fg": "#065F46",
        "correct_border": "#10B981",
        "exp_bg": "#FFFAFA",
    },
    {
        "name": "Slate Cobalt & Sand",
        "accent": "#1D4ED8",
        "accent_soft": "#DBEAFE",
        "accent_border": "#3B82F6",
        "ink": "#0F172A",
        "muted": "#475569",
        "rule": "#E2E8F0",
        "correct_bg": "#ECFDF5",
        "correct_fg": "#065F46",
        "correct_border": "#10B981",
        "exp_bg": "#F8FAFC",
    },
    {
        "name": "Forest Pine & Gold",
        "accent": "#15803D",
        "accent_soft": "#DCFCE7",
        "accent_border": "#22C55E",
        "ink": "#14261B",
        "muted": "#466150",
        "rule": "#DCE8E0",
        "correct_bg": "#F0FDF4",
        "correct_fg": "#14532D",
        "correct_border": "#16A34A",
        "exp_bg": "#F9FCFA",
    },
    {
        "name": "Plum & Warm Coral",
        "accent": "#7E22CE",
        "accent_soft": "#F3E8FF",
        "accent_border": "#A855F7",
        "ink": "#241533",
        "muted": "#5C4970",
        "rule": "#E6DFEE",
        "correct_bg": "#ECFDF5",
        "correct_fg": "#065F46",
        "correct_border": "#10B981",
        "exp_bg": "#FCFaff",
    },
    {
        "name": "Charcoal & Terracotta",
        "accent": "#C2410C",
        "accent_soft": "#FFEDD5",
        "accent_border": "#FB923C",
        "ink": "#1F1A17",
        "muted": "#5E524B",
        "rule": "#E8E0DA",
        "correct_bg": "#ECFDF5",
        "correct_fg": "#065F46",
        "correct_border": "#10B981",
        "exp_bg": "#FFFAF7",
    },
]


def pick_palette(seed_key: str) -> dict:
    digest = hashlib.sha256(seed_key.encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(PALETTES)
    return PALETTES[idx]


def slugify(name: str) -> str:
    clean = re.sub(r"[^\w\s-]", "", (name or "Unclassified").strip())
    clean = re.sub(r"[-\s]+", "_", clean)
    return clean or "Unclassified"


def strip_option_prefix(opt: str) -> str:
    return re.sub(r"^[A-Da-d][.)]\s*", "", (opt or "").strip())


def is_correct_option(opt_raw: str, correct_raw: str) -> bool:
    o = (opt_raw or "").strip()
    c = (correct_raw or "").strip()
    if not o or not c:
        return False
    if o.lower() == c.lower():
        return True
    o_clean = strip_option_prefix(o).lower()
    c_clean = strip_option_prefix(c).lower()
    if o_clean and c_clean and o_clean == c_clean:
        return True
    if len(c) == 1 and c.isalpha():
        return o[:1].lower() == c.lower()
    return False


def render_html(title: str, subtitle: str, items: list[dict], show_answers: bool, pal: dict) -> str:
    mode_label = "Answer Key & Explanations" if show_answers else "Practice Edition"
    rows_html = []

    for idx, q in enumerate(items, start=1):
        qid = html.escape(str(q.get("id", f"Q{idx}")))
        topic = html.escape(str(q.get("topic", "General")))
        q_text = html.escape(str(q.get("question", "")).strip())
        correct_raw = str(q.get("correct_answer", "")).strip()
        explanation = html.escape(str(q.get("explanation", "")).strip())
        options = q.get("options") or []

        labels = ["A", "B", "C", "D", "E", "F"]
        opt_items = []
        matched_any = False

        for i, raw_opt in enumerate(options):
            lbl = labels[i] if i < len(labels) else str(i + 1)
            opt_text = html.escape(strip_option_prefix(str(raw_opt)))
            correct = show_answers and is_correct_option(str(raw_opt), correct_raw)
            if correct:
                matched_any = True
            cls = "opt is-correct" if correct else "opt"
            badge = ' <span class="check">✓</span>' if correct else ""
            opt_items.append(
                f'<li class="{cls}"><span class="opt-key">{lbl}</span><span class="opt-val">{opt_text}{badge}</span></li>'
            )

        notes_html = ""
        if show_answers:
            parts = []
            if not matched_any and correct_raw:
                parts.append(
                    f'<div class="key-line"><strong>Answer:</strong> {html.escape(correct_raw)}</div>'
                )
            if explanation:
                parts.append(
                    f'<div class="note"><em>Note:</em> {explanation}</div>'
                )
            notes_html = "".join(parts)

        rows_html.append(
            f"""
            <section class="item">
              <div class="item-head">
                <span class="q-idx">{idx:02d}</span>
                <span class="q-topic">{topic}</span>
                <span class="q-code">{qid}</span>
              </div>
              <p class="stem">{q_text}</p>
              <ul class="opts">{''.join(opt_items)}</ul>
              {notes_html}
            </section>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(title)} — {html.escape(mode_label)}</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 16mm 16mm 18mm 16mm;
    @top-right {{
      content: "{html.escape(pal['name'])}";
      font-size: 7.5pt;
      color: {pal['muted']};
      letter-spacing: 0.4px;
    }}
    @bottom-left {{
      content: "{html.escape(title)} · {html.escape(mode_label)}";
      font-size: 7.8pt;
      color: {pal['muted']};
    }}
    @bottom-right {{
      content: "Page " counter(page) " / " counter(pages);
      font-size: 7.8pt;
      color: {pal['muted']};
    }}
  }}
  body {{
    font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
    font-size: 9.6pt;
    line-height: 1.5;
    color: {pal['ink']};
    background: #FFFFFF;
    margin: 0;
  }}
  .masthead {{
    border-top: 3px solid {pal['accent']};
    border-bottom: 1px solid {pal['rule']};
    padding: 12px 0 11px 0;
    margin-bottom: 16px;
  }}
  .kicker {{
    font-size: 7.5pt;
    text-transform: uppercase;
    letter-spacing: 1.1px;
    color: {pal['accent']};
    font-weight: 700;
    margin-bottom: 4px;
  }}
  .masthead h1 {{
    font-family: "DejaVu Serif", "Liberation Serif", Georgia, serif;
    font-size: 18pt;
    font-weight: 700;
    line-height: 1.2;
    color: {pal['ink']};
    margin: 0 0 6px 0;
  }}
  .meta-strip {{
    font-size: 8.3pt;
    color: {pal['muted']};
  }}
  .pill {{
    display: inline-block;
    background: {pal['accent_soft']};
    color: {pal['accent']};
    font-weight: 700;
    font-size: 7.5pt;
    padding: 1px 7px;
    border-radius: 999px;
    margin-right: 8px;
  }}
  .item {{
    padding: 10px 0 12px 0;
    border-bottom: 1px solid {pal['rule']};
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .item:last-child {{
    border-bottom: none;
  }}
  .item-head {{
    display: flex;
    align-items: baseline;
    gap: 8px;
    font-size: 7.8pt;
    margin-bottom: 4px;
  }}
  .q-idx {{
    font-family: "DejaVu Serif", Georgia, serif;
    font-weight: 700;
    font-size: 9.2pt;
    color: {pal['accent']};
  }}
  .q-topic {{
    color: {pal['muted']};
    font-weight: 600;
  }}
  .q-code {{
    margin-left: auto;
    font-family: monospace;
    font-size: 7.3pt;
    color: {pal['muted']};
  }}
  .stem {{
    margin: 0 0 7px 0;
    font-size: 9.9pt;
    font-weight: 600;
    color: {pal['ink']};
  }}
  .opts {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 5px 14px;
  }}
  .opt {{
    display: flex;
    align-items: baseline;
    gap: 6px;
    padding: 4px 8px;
    border-radius: 5px;
    font-size: 9.1pt;
  }}
  .opt-key {{
    font-weight: 700;
    font-size: 8pt;
    color: {pal['accent']};
    min-width: 14px;
  }}
  .opt.is-correct {{
    background: {pal['correct_bg']};
    color: {pal['correct_fg']};
    font-weight: 700;
    box-shadow: inset 2.5px 0 0 {pal['correct_border']};
  }}
  .opt.is-correct .opt-key {{
    color: {pal['correct_fg']};
  }}
  .check {{
    color: {pal['correct_border']};
    font-weight: 700;
    margin-left: 4px;
  }}
  .key-line {{
    margin-top: 7px;
    font-size: 8.6pt;
    color: {pal['correct_fg']};
  }}
  .note {{
    margin-top: 7px;
    padding: 6px 10px;
    background: {pal['exp_bg']};
    border-left: 2.5px solid {pal['accent_border']};
    font-size: 8.6pt;
    color: {pal['muted']};
  }}
  .note em {{
    font-style: normal;
    font-weight: 700;
    color: {pal['ink']};
  }}
</style>
</head>
<body>
  <header class="masthead">
    <div class="kicker">Study Folio · {html.escape(mode_label)}</div>
    <h1>{html.escape(title)}</h1>
    <div class="meta-strip"><span class="pill">{len(items)} Questions</span>{html.escape(subtitle)}</div>
  </header>
  <main>
    {''.join(rows_html)}
  </main>
</body>
</html>
"""


def write_pair(out_stem: Path, title: str, subtitle: str, items: list[dict]):
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    p_practice = out_stem.parent / f"{out_stem.name}_practice.pdf"
    p_key = out_stem.parent / f"{out_stem.name}_key_explained.pdf"

    pal_practice = pick_palette(str(p_practice))
    pal_key = pick_palette(str(p_key))

    HTML(string=render_html(title, subtitle, items, show_answers=False, pal=pal_practice)).write_pdf(p_practice)
    HTML(string=render_html(title, subtitle, items, show_answers=True, pal=pal_key)).write_pdf(p_key)


def main():
    json_files = sorted(BASE_DIR.glob("*.json"))
    by_subject = defaultdict(list)

    for p in json_files:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        default_subj = p.stem.replace("_questions", "").replace("___", " & ").replace("_", " ")
        for row in data:
            if not isinstance(row, dict):
                continue
            subj = str(row.get("subject") or default_subj).strip()
            by_subject[subj].append(row)

    for subj, items in sorted(by_subject.items()):
        subj_slug = slugify(subj)

        write_pair(
            OUT_DIR / "by_subject" / subj_slug,
            title=subj,
            subtitle=f"Complete Subject Compilation · {subj}",
            items=items,
        )
        print(f"[Subject] {subj}: {len(items)} MCQs")

        by_topic = defaultdict(list)
        for row in items:
            topic = str(row.get("topic") or "Unclassified").strip()
            by_topic[topic].append(row)

        for topic, t_items in sorted(by_topic.items()):
            t_slug = slugify(topic)
            write_pair(
                OUT_DIR / "by_topic" / subj_slug / t_slug,
                title=topic,
                subtitle=f"Subject: {subj} · Topic: {topic}",
                items=t_items,
            )
            print(f"  [Topic] {subj} / {topic}: {len(t_items)} MCQs")

    print(f"\nDone. PDFs saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
