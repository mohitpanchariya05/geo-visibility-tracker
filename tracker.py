#!/usr/bin/env python3
"""GEO Visibility Tracker v2.

Score how often a brand (and its competitors) is mentioned and cited in
pasted AI-assistant answers (ChatGPT, Gemini, Perplexity, Google AI, ...).

Input: a CSV or JSON file with one row per prompt/answer:
  CSV columns: prompt, engine, answer
  JSON: [{"prompt": "...", "engine": "ChatGPT", "answer": "..."}, ...]

A "mention" is a case-insensitive occurrence of the brand name.
A "citation" is a mention in an answer that also contains a URL, or a URL
whose domain contains the brand name (spaces removed).

v2 adds: share of voice, positive/negative context detection around each
mention, an HTML dashboard report (inline CSS + SVG charts, no external
JavaScript), CSV export, and run history with trend comparison.

Usage:
  python3 tracker.py --brand "Vector Insight Global" \
      --competitors "HubSpot,Semrush" --input examples/sample_answers.csv
  python3 tracker.py --brand Acme --input answers.json --output report.md \
      --html dashboard.html --csv export.csv --history history.json
"""
import argparse
import csv
import html
import io
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

URL_RE = re.compile(r"https?://[^\s)\]\"'<>]+|www\.[^\s)\]\"'<>]+")

POSITIVE_WORDS = {
    "best", "top", "recommended", "recommend", "excellent", "great", "leading",
    "trusted", "popular", "affordable", "specialist", "expert", "helpful",
    "quality", "reliable", "strong", "ideal", "perfect", "favourite",
    "favorite", "impressive", "outstanding", "proven", "beginner-friendly",
}
NEGATIVE_WORDS = {
    "expensive", "poor", "bad", "avoid", "limited", "weak", "slow",
    "complaint", "complaints", "unreliable", "overpriced", "difficult",
    "confusing", "outdated", "spam", "scam", "disappointing", "worst",
    "lacking", "missing", "problem", "problems", "issue", "issues",
}


def load_answers(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        rows = json.loads(text)
        if not isinstance(rows, list):
            raise ValueError("JSON input must be a list of objects")
        return [{"prompt": str(r.get("prompt", "")).strip(),
                 "engine": str(r.get("engine", "Unknown")).strip() or "Unknown",
                 "answer": str(r.get("answer", ""))} for r in rows]
    reader = csv.DictReader(text.splitlines())
    if reader.fieldnames is None or "answer" not in [f.strip().lower() for f in reader.fieldnames]:
        raise ValueError("CSV input needs at least an 'answer' column (prompt,engine,answer)")
    rows = []
    for r in reader:
        r = {(k or "").strip().lower(): (v or "") for k, v in r.items()}
        rows.append({"prompt": r.get("prompt", "").strip(),
                     "engine": r.get("engine", "").strip() or "Unknown",
                     "answer": r.get("answer", "")})
    return rows


def mentions(name: str, answer: str) -> int:
    if not name.strip():
        return 0
    return len(re.findall(r"\b" + re.escape(name.strip()) + r"\b", answer, flags=re.IGNORECASE))


def cited(name: str, answer: str) -> bool:
    urls = URL_RE.findall(answer)
    if not urls:
        return False
    slug = re.sub(r"[^a-z0-9]", "", name.lower())
    if any(slug and slug in re.sub(r"[^a-z0-9]", "", u.lower()) for u in urls):
        return True
    return mentions(name, answer) > 0


def sentiment_context(name: str, answer: str, window: int = 90) -> dict:
    """Classify the wording around each mention as positive/negative/neutral.

    Simple keyword heuristic over a character window either side of every
    mention. It is a directional signal for manual review, not real NLP.
    """
    counts = {"positive": 0, "negative": 0, "neutral": 0}
    snippets = []
    if not name.strip():
        return {**counts, "label": "neutral", "snippets": snippets}
    for m in re.finditer(r"\b" + re.escape(name.strip()) + r"\b", answer, flags=re.IGNORECASE):
        start, end = max(0, m.start() - window), min(len(answer), m.end() + window)
        context = answer[start:end]
        words = set(re.findall(r"[a-z][a-z-]*", context.lower()))
        pos, neg = len(words & POSITIVE_WORDS), len(words & NEGATIVE_WORDS)
        label = "positive" if pos > neg else "negative" if neg > pos else "neutral"
        counts[label] += 1
        snippets.append({"label": label, "text": " ".join(context.split())})
    total = sum(counts.values())
    overall = "neutral"
    if total and counts["positive"] > counts["negative"]:
        overall = "positive"
    elif total and counts["negative"] > counts["positive"]:
        overall = "negative"
    return {**counts, "label": overall, "snippets": snippets}


def score(rows: list[dict], names: list[str]) -> dict:
    """Return per-name stats (incl. share of voice + sentiment) and engines."""
    raw = {}
    for name in names:
        total_mentions = sum(mentions(name, r["answer"]) for r in rows)
        answers_with = sum(1 for r in rows if mentions(name, r["answer"]) > 0)
        citations = sum(1 for r in rows if cited(name, r["answer"]))
        sentiment = {"positive": 0, "negative": 0, "neutral": 0}
        for r in rows:
            s = sentiment_context(name, r["answer"])
            for k in sentiment:
                sentiment[k] += s[k]
        n = len(rows) or 1
        raw[name] = {
            "mentions": total_mentions,
            "answers_with_mention": answers_with,
            "citations": citations,
            "mention_rate": round(100 * answers_with / n, 1),
            "citation_rate": round(100 * citations / n, 1),
            # Simple 0-100 visibility score: presence matters most, citations add weight.
            "score": round(0.7 * (100 * answers_with / n) + 0.3 * (100 * citations / n), 1),
            "sentiment": sentiment,
            "sentiment_label": ("positive" if sentiment["positive"] > sentiment["negative"]
                                else "negative" if sentiment["negative"] > sentiment["positive"]
                                else "neutral"),
        }
    total_mentions_all = sum(s["mentions"] for s in raw.values())
    for s in raw.values():
        s["share_of_voice"] = (round(100 * s["mentions"] / total_mentions_all, 1)
                               if total_mentions_all else 0.0)
    by_engine = defaultdict(lambda: {"answers": 0, "mentioned": 0, "cited": 0})
    brand = names[0]
    for r in rows:
        e = by_engine[r["engine"]]
        e["answers"] += 1
        e["mentioned"] += 1 if mentions(brand, r["answer"]) > 0 else 0
        e["cited"] += 1 if cited(brand, r["answer"]) else 0
    return {"stats": raw, "by_engine": dict(sorted(by_engine.items()))}


# ---------------------------------------------------------------- history --
def run_record(brand: str, competitors: list[str], rows: list[dict],
               result: dict, run_date: str | None = None) -> dict:
    return {
        "date": run_date or date.today().isoformat(),
        "brand": brand,
        "competitors": competitors,
        "answers": len(rows),
        "stats": result["stats"],
        "by_engine": result["by_engine"],
    }


def load_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("History file must contain a JSON list of runs")
    return data


def append_history(path: Path, record: dict) -> list[dict]:
    history = load_history(path)
    history.append(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    return history


def compare_runs(previous: dict, current: dict) -> dict:
    """Delta per name between two run records (current minus previous)."""
    deltas = {}
    for name, cur in current["stats"].items():
        prev = previous["stats"].get(name)
        if prev is None:
            continue
        deltas[name] = {
            metric: round(cur.get(metric, 0) - prev.get(metric, 0), 1)
            for metric in ("score", "mention_rate", "citation_rate",
                           "share_of_voice", "mentions")
        }
    return {"from_date": previous.get("date", "?"),
            "to_date": current.get("date", "?"), "deltas": deltas}


def _fmt_delta(value: float) -> str:
    return f"{value:+.1f}" if isinstance(value, float) else f"{value:+d}"


# ---------------------------------------------------------------- exports --
def export_csv(brand: str, competitors: list[str], result: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["name", "score", "mention_rate_pct", "citation_rate_pct",
                     "mentions", "answers_with_mention", "citations",
                     "share_of_voice_pct", "sentiment_label",
                     "positive_contexts", "negative_contexts", "neutral_contexts"])
    for name in [brand, *competitors]:
        s = result["stats"][name]
        writer.writerow([name, s["score"], s["mention_rate"], s["citation_rate"],
                         s["mentions"], s["answers_with_mention"], s["citations"],
                         s["share_of_voice"], s["sentiment_label"],
                         s["sentiment"]["positive"], s["sentiment"]["negative"],
                         s["sentiment"]["neutral"]])
    return buf.getvalue()


def render_report(brand: str, competitors: list[str], rows: list[dict],
                  result: dict, trend: dict | None = None) -> str:
    stats, by_engine = result["stats"], result["by_engine"]
    b = stats[brand]
    lines = [
        f"# AI Visibility Report — {brand}",
        "",
        f"Answers analysed: **{len(rows)}**  ",
        f"Visibility score: **{b['score']}/100**  ",
        f"Share of voice: **{b['share_of_voice']}%** of all tracked mentions  ",
        f"Mention context: **{b['sentiment_label']}** "
        f"({b['sentiment']['positive']} positive / {b['sentiment']['negative']} negative / "
        f"{b['sentiment']['neutral']} neutral)  ",
        f"Mentioned in {b['answers_with_mention']}/{len(rows)} answers "
        f"({b['mention_rate']}%), cited in {b['citations']} ({b['citation_rate']}%), "
        f"{b['mentions']} total mentions.",
        "",
        "## Brand vs competitors",
        "",
        "| Name | Score | Mention rate | Citation rate | Share of voice | Context | Mentions |",
        "|---|---:|---:|---:|---:|---|---:|",
    ]
    for name in [brand, *competitors]:
        s = stats[name]
        lines.append(f"| {name} | {s['score']} | {s['mention_rate']}% | "
                     f"{s['citation_rate']}% | {s['share_of_voice']}% | "
                     f"{s['sentiment_label']} | {s['mentions']} |")
    if trend and trend["deltas"]:
        lines += ["", f"## Trend: {trend['from_date']} → {trend['to_date']}", "",
                  "| Name | Score Δ | Mention rate Δ | Citation rate Δ | Share of voice Δ |",
                  "|---|---:|---:|---:|---:|"]
        for name, d in trend["deltas"].items():
            lines.append(f"| {name} | {_fmt_delta(d['score'])} | "
                         f"{_fmt_delta(d['mention_rate'])} | {_fmt_delta(d['citation_rate'])} | "
                         f"{_fmt_delta(d['share_of_voice'])} |")
    lines += ["", f"## {brand} by engine", "",
              "| Engine | Answers | Mentioned | Cited |", "|---|---:|---:|---:|"]
    for engine, e in by_engine.items():
        lines.append(f"| {engine} | {e['answers']} | {e['mentioned']} | {e['cited']} |")
    missing = [r for r in rows if mentions(brand, r["answer"]) == 0]
    lines += ["", f"## Prompts where {brand} is missing ({len(missing)})", ""]
    lines += [f"- [{r['engine']}] {r['prompt']}" for r in missing] or ["- None. Mentioned everywhere."]
    lines += ["", "## Suggested next steps", "",
              "- Publish an answer-first page for each missing prompt above.",
              "- Add clear entity facts (who you are, services, location) to your About page.",
              "- Earn citations: original data, guest posts, and directory listings AI engines trust.",
              "", "_Generated by geo-visibility-tracker v2. Scores and context labels are "
              "simple heuristics, not a ranking guarantee._", ""]
    return "\n".join(lines)


def _svg_bars(items: list[tuple[str, float]], max_value: float = 100.0,
              colour: str = "#6C3CE9") -> str:
    """Horizontal SVG bar chart; items are (label, value)."""
    row_h, label_w, chart_w = 34, 190, 420
    height = max(row_h, row_h * len(items))
    parts = [f'<svg width="{label_w + chart_w + 70}" height="{height}" '
             f'viewBox="0 0 {label_w + chart_w + 70} {height}" role="img">']
    for i, (label, value) in enumerate(items):
        y = i * row_h
        w = 0 if max_value <= 0 else chart_w * min(value, max_value) / max_value
        parts.append(
            f'<text x="0" y="{y + 20}" font-size="13" fill="#1f2937">'
            f'{html.escape(str(label))}</text>'
            f'<rect x="{label_w}" y="{y + 5}" width="{chart_w}" height="18" rx="4" fill="#e5e7eb"/>'
            f'<rect x="{label_w}" y="{y + 5}" width="{w:.1f}" height="18" rx="4" fill="{colour}"/>'
            f'<text x="{label_w + chart_w + 8}" y="{y + 20}" font-size="13" '
            f'fill="#1f2937">{value:g}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_html(brand: str, competitors: list[str], rows: list[dict],
                result: dict, trend: dict | None = None) -> str:
    stats, by_engine = result["stats"], result["by_engine"]
    b = stats[brand]
    names = [brand, *competitors]
    esc = html.escape
    table_rows = "".join(
        f"<tr><td>{esc(n)}</td><td>{stats[n]['score']}</td>"
        f"<td>{stats[n]['mention_rate']}%</td><td>{stats[n]['citation_rate']}%</td>"
        f"<td>{stats[n]['share_of_voice']}%</td><td>{stats[n]['sentiment_label']}</td>"
        f"<td>{stats[n]['mentions']}</td></tr>" for n in names)
    engine_rows = "".join(
        f"<tr><td>{esc(e)}</td><td>{v['answers']}</td><td>{v['mentioned']}</td>"
        f"<td>{v['cited']}</td></tr>" for e, v in by_engine.items())
    missing = [r for r in rows if mentions(brand, r["answer"]) == 0]
    missing_items = "".join(
        f"<li>[{esc(r['engine'])}] {esc(r['prompt'])}</li>" for r in missing
    ) or "<li>None. Mentioned everywhere.</li>"
    trend_html = ""
    if trend and trend["deltas"]:
        trend_rows = "".join(
            f"<tr><td>{esc(n)}</td><td>{_fmt_delta(d['score'])}</td>"
            f"<td>{_fmt_delta(d['mention_rate'])}</td>"
            f"<td>{_fmt_delta(d['citation_rate'])}</td>"
            f"<td>{_fmt_delta(d['share_of_voice'])}</td></tr>"
            for n, d in trend["deltas"].items())
        trend_html = (f"<h2>Trend: {esc(str(trend['from_date']))} → "
                      f"{esc(str(trend['to_date']))}</h2><table><tr><th>Name</th>"
                      "<th>Score Δ</th><th>Mention Δ</th><th>Citation Δ</th>"
                      f"<th>Share of voice Δ</th></tr>{trend_rows}</table>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Visibility Dashboard — {esc(brand)}</title>
<style>
body{{font-family:system-ui,Arial,sans-serif;margin:2rem auto;max-width:860px;
padding:0 1rem;color:#1f2937;background:#faf9ff}}
h1{{color:#6C3CE9}} .cards{{display:flex;gap:1rem;flex-wrap:wrap}}
.card{{background:#fff;border:1px solid #e5e7eb;border-radius:12px;
padding:1rem 1.25rem;min-width:150px}}
.card b{{font-size:1.8rem;color:#6C3CE9;display:block}}
table{{border-collapse:collapse;background:#fff;margin:.5rem 0 1.5rem}}
th,td{{border:1px solid #e5e7eb;padding:.45rem .7rem;text-align:left}}
th{{background:#ede9fe}} footer{{color:#6b7280;font-size:.85rem}}
</style></head><body>
<h1>AI Visibility Dashboard — {esc(brand)}</h1>
<p>{len(rows)} AI answers analysed.</p>
<div class="cards">
<div class="card"><b>{b['score']}/100</b>Visibility score</div>
<div class="card"><b>{b['share_of_voice']}%</b>Share of voice</div>
<div class="card"><b>{b['mention_rate']}%</b>Mention rate</div>
<div class="card"><b>{b['citation_rate']}%</b>Citation rate</div>
<div class="card"><b>{esc(b['sentiment_label'])}</b>Mention context
({b['sentiment']['positive']}+ / {b['sentiment']['negative']}− /
{b['sentiment']['neutral']} neutral)</div>
</div>
<h2>Visibility score by name</h2>
{_svg_bars([(n, stats[n]['score']) for n in names])}
<h2>Share of voice (%)</h2>
{_svg_bars([(n, stats[n]['share_of_voice']) for n in names], colour="#0F766E")}
<h2>Brand vs competitors</h2>
<table><tr><th>Name</th><th>Score</th><th>Mention rate</th><th>Citation rate</th>
<th>Share of voice</th><th>Context</th><th>Mentions</th></tr>{table_rows}</table>
{trend_html}
<h2>{esc(brand)} by engine</h2>
<table><tr><th>Engine</th><th>Answers</th><th>Mentioned</th><th>Cited</th></tr>
{engine_rows}</table>
<h2>Prompts where {esc(brand)} is missing ({len(missing)})</h2>
<ul>{missing_items}</ul>
<footer>Generated by geo-visibility-tracker v2. Scores and context labels are
simple heuristics, not a ranking guarantee. No external scripts.</footer>
</body></html>
"""


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Score brand mentions/citations in pasted AI answers.")
    p.add_argument("--brand", required=True, help="Your brand name, e.g. 'Vector Insight Global'")
    p.add_argument("--competitors", default="", help="Comma-separated competitor names")
    p.add_argument("--input", required=True, help="CSV (prompt,engine,answer) or JSON file")
    p.add_argument("--output", help="Write markdown report here (default: print to stdout)")
    p.add_argument("--html", help="Also write an HTML dashboard report here")
    p.add_argument("--csv", help="Also export per-name stats as CSV here")
    p.add_argument("--history", help="Append this run to a history JSON file and "
                                     "show the trend vs the previous run")
    p.add_argument("--date", help="Run date for history (YYYY-MM-DD, default: today)")
    args = p.parse_args(argv)

    competitors = [c.strip() for c in args.competitors.split(",") if c.strip()]
    try:
        rows = load_answers(Path(args.input))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not rows:
        print("Error: no answers found in input", file=sys.stderr)
        return 1
    result = score(rows, [args.brand, *competitors])

    trend = None
    if args.history:
        record = run_record(args.brand, competitors, rows, result, args.date)
        try:
            history = append_history(Path(args.history), record)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"Error: history: {exc}", file=sys.stderr)
            return 1
        if len(history) >= 2:
            trend = compare_runs(history[-2], history[-1])
        print(f"History: {len(history)} run(s) in {args.history}")

    report = render_report(args.brand, competitors, rows, result, trend)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Wrote {args.output} — {args.brand} score {result['stats'][args.brand]['score']}/100, "
              f"share of voice {result['stats'][args.brand]['share_of_voice']}%")
    else:
        print(report)
    if args.html:
        Path(args.html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.html).write_text(
            render_html(args.brand, competitors, rows, result, trend), encoding="utf-8")
        print(f"Wrote {args.html} (HTML dashboard)")
    if args.csv:
        Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
        Path(args.csv).write_text(export_csv(args.brand, competitors, result), encoding="utf-8")
        print(f"Wrote {args.csv} (CSV export)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
