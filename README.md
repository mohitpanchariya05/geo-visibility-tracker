# GEO Visibility Tracker

A small Python CLI that scores how often your brand — and your competitors —
is **mentioned and cited** in AI-assistant answers (ChatGPT, Gemini,
Perplexity, Google AI). Built by Mohit Panchariya as a working companion to
manual GEO (generative engine optimization) audits: paste in the answers you
collected, get a markdown report with a 0–100 visibility score, a
brand-vs-competitors table, a per-engine breakdown, and the list of prompts
where your brand is missing.

Pure Python 3 standard library. No API keys, no network calls.

## Usage

Prepare a CSV with columns `prompt,engine,answer` (or a JSON list of
`{"prompt": ..., "engine": ..., "answer": ...}` objects), then:

```bash
python3 tracker.py --brand "Vector Insight Global" \
    --competitors "HubSpot,Semrush" \
    --input examples/sample_answers.csv \
    --output examples/sample_report.md
```

Omit `--output` to print the report to the terminal.

## How scoring works

- **Mention** — case-insensitive whole-word occurrence of the name.
- **Citation** — the name appears in an answer containing a URL, or a URL
  domain contains the brand name.
- **Score** — `0.7 × mention rate + 0.3 × citation rate` (percentages).
  A simple heuristic for tracking progress over time, not a ranking guarantee.

## Verified demo (sample data in `examples/`)

```
$ python3 tracker.py --brand "Vector Insight Global" --competitors "HubSpot,Semrush" \
    --input examples/sample_answers.csv --output examples/sample_report.md
Wrote examples/sample_report.md — Vector Insight Global score 40.0/100
```

Sample result: mentioned in 3/6 answers (50%), cited in 1 (16.7%);
HubSpot scored 75.0 and Semrush 51.7 on the same answers. Full output:
[`examples/sample_report.md`](examples/sample_report.md).

## Tests

```bash
python3 -m unittest discover -s tests -v   # 4 tests
```

## Roadmap

- Track score history over time (append runs to a CSV)
- Sentiment/context snippet around each mention
- Export competitor-only prompts as a content-gap list
