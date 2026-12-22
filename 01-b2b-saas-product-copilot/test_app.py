import json
import unittest
from unittest.mock import patch, Mock

from streamlit.testing.v1 import AppTest
from agents import run
from demo_data import IDEA, ANALYSIS, STRATEGY, CRITIQUE


class CopilotTest(unittest.TestCase):
    def test_metrics(self):
        metrics = STRATEGY.Юнит_экономика.metrics()
        self.assertEqual(list(metrics.values()), [40000, 180000, 1500000, 6, 2])

    @patch("agents.OpenAI")
    def test_pipeline(self, client):
        parse = client.return_value.responses.parse
        demo = [ANALYSIS, STRATEGY, CRITIQUE]
        parse.side_effect = [Mock(output_parsed=x) for x in demo]
        self.assertEqual(run(IDEA, "fake", Mock()), demo)
        for i, call in enumerate(parse.call_args_list):
            context = json.loads(call.kwargs["input"][1]["content"])
            self.assertEqual(list(context.values()), [IDEA] + [x.model_dump() for x in demo[:i]])
            self.assertIs(call.kwargs["text_format"], type(demo[i]))

    @patch("agents.OpenAI")
    def test_demo(self, client):
        app = AppTest.from_file("app.py", default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.tabs), 3)
        self.assertEqual(len(app.metric), 5)
        self.assertEqual(len(app.get("download_button")), 1)
        self.assertIn("CustDev", " ".join(m.value for m in app.markdown))
        app.toggle[0].set_value(False).run()
        self.assertFalse(app.metric)
        app.button[0].click().run()
        self.assertTrue(app.warning)
        client.assert_not_called()
