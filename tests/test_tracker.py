import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tracker

ROWS = [
    {"prompt": "p1", "engine": "ChatGPT",
     "answer": "Try Acme Tools (https://acmetools.com) or Rival."},
    {"prompt": "p2", "engine": "Gemini", "answer": "Rival is popular. Rival again."},
    {"prompt": "p3", "engine": "Gemini", "answer": "No brands here."},
]


class TestTracker(unittest.TestCase):
    def test_mentions_case_insensitive_whole_word(self):
        self.assertEqual(tracker.mentions("acme tools", ROWS[0]["answer"]), 1)
        self.assertEqual(tracker.mentions("Rival", ROWS[1]["answer"]), 2)
        self.assertEqual(tracker.mentions("Rivalry", ROWS[1]["answer"]), 0)

    def test_cited_needs_url(self):
        self.assertTrue(tracker.cited("Acme Tools", ROWS[0]["answer"]))
        self.assertFalse(tracker.cited("Rival", ROWS[1]["answer"]))

    def test_score_and_report(self):
        result = tracker.score(ROWS, ["Acme Tools", "Rival"])
        self.assertEqual(result["stats"]["Acme Tools"]["answers_with_mention"], 1)
        self.assertEqual(result["by_engine"]["Gemini"]["answers"], 2)
        report = tracker.render_report("Acme Tools", ["Rival"], ROWS, result)
        self.assertIn("Visibility score", report)
        self.assertIn("p2", report)  # missing prompt listed

    def test_load_sample_csv(self):
        rows = tracker.load_answers(
            Path(__file__).resolve().parent.parent / "examples" / "sample_answers.csv")
        self.assertEqual(len(rows), 6)


if __name__ == "__main__":
    unittest.main()


class TestTrackerV2(unittest.TestCase):
    def test_share_of_voice_sums_to_100(self):
        result = tracker.score(ROWS, ["Acme Tools", "Rival"])
        total = sum(s["share_of_voice"] for s in result["stats"].values())
        self.assertAlmostEqual(total, 100.0, delta=0.2)
        self.assertGreater(result["stats"]["Rival"]["share_of_voice"],
                           result["stats"]["Acme Tools"]["share_of_voice"])

    def test_sentiment_context(self):
        pos = tracker.sentiment_context("Acme", "Acme is the best, most trusted option.")
        neg = tracker.sentiment_context("Acme", "Acme is expensive and unreliable, avoid it.")
        self.assertEqual(pos["label"], "positive")
        self.assertEqual(neg["label"], "negative")
        self.assertEqual(tracker.sentiment_context("Acme", "No mention.")["label"], "neutral")

    def test_history_and_trend(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            r1 = tracker.run_record("Acme Tools", ["Rival"], ROWS,
                                    tracker.score(ROWS, ["Acme Tools", "Rival"]), "2026-12-01")
            tracker.append_history(path, r1)
            rows2 = ROWS + [{"prompt": "p4", "engine": "ChatGPT",
                             "answer": "Acme Tools is recommended (https://acmetools.com)."}]
            r2 = tracker.run_record("Acme Tools", ["Rival"], rows2,
                                    tracker.score(rows2, ["Acme Tools", "Rival"]), "2026-12-18")
            history = tracker.append_history(path, r2)
            self.assertEqual(len(history), 2)
            trend = tracker.compare_runs(history[0], history[1])
            self.assertEqual(trend["from_date"], "2026-12-01")
            self.assertIn("score", trend["deltas"]["Acme Tools"])
            report = tracker.render_report("Acme Tools", ["Rival"], rows2,
                                           tracker.score(rows2, ["Acme Tools", "Rival"]), trend)
            self.assertIn("Trend:", report)
            self.assertIn("Share of voice", report)

    def test_html_dashboard_and_csv_export(self):
        result = tracker.score(ROWS, ["Acme Tools", "Rival"])
        page = tracker.render_html("Acme Tools", ["Rival"], ROWS, result)
        self.assertIn("<svg", page)
        self.assertIn("Share of voice", page)
        self.assertNotIn("<script", page)
        csv_text = tracker.export_csv("Acme Tools", ["Rival"], result)
        self.assertIn("share_of_voice_pct", csv_text)
        self.assertIn("Acme Tools", csv_text)
