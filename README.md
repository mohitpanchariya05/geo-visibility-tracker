# GEO Visibility Tracker

A Python CLI that scores how often your brand — and your competitors — is
**mentioned and cited** in AI-assistant answers (ChatGPT, Gemini,
Perplexity, Google AI). Built by Mohit Panchariya as a working companion to
manual GEO (generative engine optimization) audits: paste in the answers you
collected, get a report with a 0–100 visibility score, share of voice,
mention-context (positive/negative) detection, a brand-vs-competitors
table, a per-engine breakdown, and the prompts where your brand is missing.

**v2:** HTML dashboard report (inline CSS + SVG charts, zero external
JavaScript), run history in JSON with trend comparison between runs,
share-of-voice %, sentiment-ish context detection, and CSV export.

Pure Python 3 standard library. No API keys, no network calls.

## Usage

Prepare a CSV with columns `prompt,engine,answer` (or a JSON list of
`{"prompt": ..., "engine": ..., "answer": ...}` objects), then:

```bash
python3 tracker.py --brand "Vector Insight Global" \
    --competitors "HubSpot,Semrush" \
    --input examples/sample_answers_week2.csv \
    --output examples/sample_report.md \
    --html examples/sample_dashboard.html \
    --csv examples/sample_export.csv \
    --history examples/history.json
```

- `--output` — markdown report (omit to print to terminal)
- `--html` — standalone HTML dashboard with SVG bar charts
- `--csv` — per-name stats export for spreadsheets
- `--history` — append this run to a JSON history file; from the second
  run on, reports include a trend table vs the previous run
  (`--date YYYY-MM-DD` overrides the run date)

## How scoring works

- **Mention** — case-insensitive whole-word occurrence of the name.
- **Citation** — the name appears in an answer containing a URL, or a URL
  domain contains the brand name.
- **Score** — `0.7 × mention rate + 0.3 × citation rate` (percentages).
- **Share of voice** — your mentions ÷ all tracked mentions (brand +
  competitors), as a percentage.
- **Mention context** — keyword heuristic over the text around each
  mention (positive / negative / neutral). Directional signal for manual
  review, not real sentiment analysis.

All scores are simple heuristics for tracking progress, not ranking
guarantees.

## Verified demo (sample data in `examples/`)

Two dated runs over the sample answers (week 2 adds one more prompt where
the brand is mentioned and cited):

```
$ python3 tracker.py --brand "Vector Insight Global" --competitors "HubSpot,Semrush" \
    --input examples/sample_answers.csv --history examples/history.json \
    --date 2026-12-11 --output /tmp/r1.md
History: 1 run(s) in examples/history.json
Wrote /tmp/r1.md — Vector Insight Global score 40.0/100, share of voice 23.1%

$ python3 tracker.py --brand "Vector Insight Global" --competitors "HubSpot,Semrush" \
    --input examples/sample_answers_week2.csv \
    --output examples/sample_report.md --html examples/sample_dashboard.html \
    --csv examples/sample_export.csv --history examples/history.json --date 2026-12-18
History: 2 run(s) in examples/history.json
Wrote examples/sample_report.md — Vector Insight Global score 48.6/100, share of voice 26.7%
Wrote examples/sample_dashboard.html (HTML dashboard)
Wrote examples/sample_export.csv (CSV export)
```

Week-2 result: score **48.6/100** (trend **+8.6**), share of voice
**26.7%**, mentioned in 4/7 answers (57.1%), cited in 2 (28.6%), mention
context positive (2 positive / 0 negative / 2 neutral). HubSpot scored
78.6 with 46.7% share of voice; Semrush 44.3. Full outputs:
[`examples/sample_report.md`](examples/sample_report.md),
[`examples/sample_dashboard.html`](examples/sample_dashboard.html),
[`examples/sample_export.csv`](examples/sample_export.csv),
[`examples/history.json`](examples/history.json).

## Tests

```bash
python3 -m unittest discover -s tests -v   # 8 tests
```

## Roadmap

- Export competitor-only prompts as a content-gap list
- Multi-week trend chart in the HTML dashboard
- Alias matching (brand short names / abbreviations)
