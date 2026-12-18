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
