import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from groq_fact_checker import MODEL, assess


class SessionTests(unittest.TestCase):
    def test_repeat_verification_and_report_download(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py"))).run()
        self.assertFalse(app.exception)
        app.text_area(key="post_text").set_value("Mercury is the hottest planet.")
        app.multiselect[0].set_value([0, 1])

        def comparison(post, sources):
            ref = dict(id=1, stance="refutes", quote=sources[0]["passage"])
            claims = assess({"claims": [dict(text=post, factual=True, evidence=[ref])]}, sources)
            return dict(model=MODEL, claims=claims)

        with patch("groq_fact_checker.run_fact_check", side_effect=comparison) as check:
            for _ in range(2):
                next(b for b in app.button if b.label == "Verify claim").click().run()
                self.assertFalse(app.exception)
            self.assertEqual(check.call_count, 1)
            self.assertEqual(len(app.session_state["reports"]), 1)
            self.assertEqual(len(app.get("download_button")), 3)

    def test_load_example_from_live_search(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py"))).run()
        app.radio(key="research_method").set_value("Live web search").run()
        app.selectbox(key="example").set_value("Mars · हिन्दी")
        next(b for b in app.button if b.label == "Load claim and sources").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="research_method").value, "Compare passages")
        self.assertEqual(app.multiselect(key="selected_sources").value, [2, 3])
        self.assertIn("मंगल", app.text_area(key="post_text").value)
        self.assertFalse(app.session_state["reports"])
