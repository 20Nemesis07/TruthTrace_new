import unittest

from groq_fact_checker import GroqFactCheckError, assess

SOURCES = [
    dict(url="https://a.example", quality=90, passage="The room holds ten seats."),
    dict(url="https://b.example", quality=55, passage="There are nine seats."),
]


def result(*refs, factual=True):
    return assess({"claims": [{"text": "There are ten seats.", "factual": factual, "evidence": list(refs)}]}, SOURCES)[0]


def reference(idx, stance="supports"):
    return dict(id=idx, stance=stance, quote=SOURCES[idx - 1]["passage"])


class ComparisonTests(unittest.TestCase):
    def test_single_source(self):
        self.assertEqual(result(reference(1))["confidence"], 80)

    def test_duplicate_citation(self):
        self.assertEqual(len(result(reference(1), reference(1))["evidence"]), 1)

    def test_conflicting_passages(self):
        self.assertEqual(result(reference(1), reference(2, "refutes"))["verdict"], "CONFLICTING EVIDENCE")

    def test_wrong_quote_and_unknown_id(self):
        report = result(dict(reference(1), id=8), dict(reference(1), quote="There are twelve seats."))
        self.assertEqual((report["verdict"], report["confidence"]), ("UNVERIFIED", 0))

    def test_nonfactual(self):
        self.assertEqual(result(reference(1), factual=False)["evidence"], [])

    def test_invalid_schema(self):
        with self.assertRaises(GroqFactCheckError):
            result(factual="false")
