#!/usr/bin/env python3
"""GEO Visibility Tracker.

Score how often a brand (and its competitors) is mentioned and cited in
pasted AI-assistant answers (ChatGPT, Gemini, Perplexity, Google AI, ...).

Input: a CSV or JSON file with one row per prompt/answer:
  CSV columns: prompt, engine, answer
  JSON: [{"prompt": "...", "engine": "ChatGPT", "answer": "..."}, ...]

A "mention" is a case-insensitive occurrence of the brand name.
A "citation" is a mention in an answer that also contains a URL, or a URL
whose domain contains the brand name (spaces removed).

Usage:
  python3 tracker.py --brand "Vector Insight Global" \
      --competitors "HubSpot,Semrush" --input examples/sample_answers.csv
  python3 tracker.py --brand Acme --input answers.json --output report.md
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

URL_RE = re.compile(r"https?://[^\s)\]\"'<>]+|www\.[^\s)\]\"'<>]+")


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


def score(rows: list[dict], names: list[str]) -> dict:
    """Return per-name stats plus per-engine breakdown for the first name."""
    stats = {}
    for name in names:
        total_mentions = sum(mentions(name, r["answer"]) for r in rows)
        answers_with = sum(1 for r in rows if mentions(name, r["answer"]) > 0)
        citations = sum(1 for r in rows if cited(name, r["answer"]))
        n = len(rows) or 1
        stats[name] = {
            "mentions": total_mentions,
            "answers_with_mention": answers_with,
            "citations": citations,
            "mention_rate": round(100 * answers_with / n, 1),
            "citation_rate": round(100 * citations / n, 1),
            # Simple 0-100 visibility score: presence matters most, citations add weight.
            "score": round(0.7 * (100 * answers_with / n) + 0.3 * (100 * citations / n), 1),
        }
    by_engine = defaultdict(lambda: {"answers": 0, "mentioned": 0, "cited": 0})
    brand = names[0]
    for r in rows:
        e = by_engine[r["engine"]]
        e["answers"] += 1
        e["mentioned"] += 1 if mentions(brand, r["answer"]) > 0 else 0
        e["cited"] += 1 if cited(brand, r["answer"]) else 0
    return {"stats": stats, "by_engine": dict(sorted(by_engine.items()))}


def render_report(brand: str, competitors: list[str], rows: list[dict], result: dict) -> str:
    stats, by_engine = result["stats"], result["by_engine"]
    b = stats[brand]
    lines = [
        f"# AI Visibility Report — {brand}",
        "",
        f"Answers analysed: **{len(rows)}**  ",
        f"Visibility score: **{b['score']}/100**  ",
        f"Mentioned in {b['answers_with_mention']}/{len(rows)} answers "
        f"({b['mention_rate']}%), cited in {b['citations']} ({b['citation_rate']}%), "
        f"{b['mentions']} total mentions.",
        "",
        "## Brand vs competitors",
        "",
        "| Name | Score | Mention rate | Citation rate | Mentions |",
        "|---|---:|---:|---:|---:|",
    ]
    for name in [brand, *competitors]:
        s = stats[name]
        lines.append(f"| {name} | {s['score']} | {s['mention_rate']}% | "
                     f"{s['citation_rate']}% | {s['mentions']} |")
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
              "", "_Generated by geo-visibility-tracker. Scores are a simple heuristic, "
              "not a ranking guarantee._", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Score brand mentions/citations in pasted AI answers.")
    p.add_argument("--brand", required=True, help="Your brand name, e.g. 'Vector Insight Global'")
    p.add_argument("--competitors", default="", help="Comma-separated competitor names")
    p.add_argument("--input", required=True, help="CSV (prompt,engine,answer) or JSON file")
    p.add_argument("--output", help="Write markdown report here (default: print to stdout)")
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
    report = render_report(args.brand, competitors, rows, result)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Wrote {args.output} — {args.brand} score {result['stats'][args.brand]['score']}/100")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
