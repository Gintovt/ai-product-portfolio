import csv
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from openai import OpenAI
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from analyzer import Extraction, Pain, analyze
from app import TABS, backlog_table, csv_bytes, read_txt, report_md, sections
from demo_data import BACKLOG, EVIDENCE, JOURNEY, TRANSCRIPT

RESULT = EVIDENCE, JOURNEY, BACKLOG
APP = str(Path(__file__).with_name("app.py"))


class PipelineTest(unittest.TestCase):
    def test_sdk_structured_outputs(self):
        requests = []

        def respond(request):
            payload = json.loads(request.content)
            result = RESULT[len(requests)]
            requests.append(payload)
            return httpx.Response(200, json={
                "id": "resp_test", "object": "response", "status": "completed",
                "model": payload["model"], "created_at": 1,
                "output": [{"type": "message", "role": "assistant", "id": "msg_test",
                            "status": "completed", "content": [
                                {"type": "output_text", "text": result.model_dump_json(),
                                 "annotations": []}
                            ]}],
            })

        with httpx.Client(transport=httpx.MockTransport(respond)) as http:
            client = OpenAI(api_key="test", http_client=http)
            with patch("analyzer.OpenAI", return_value=client):
                self.assertEqual(analyze(TRANSCRIPT, "test"), RESULT)

        self.assertEqual(len(requests), 3)
        for request, stage in zip(requests, RESULT):
            self.assertFalse(request["store"])
            fmt = request["text"]["format"]
            self.assertTrue(fmt["strict"])
            self.assertEqual(fmt["name"], type(stage).__name__)
        inputs = [json.loads(r["input"][1]["content"]) for r in requests]
        self.assertEqual(inputs[0], {"transcript": TRANSCRIPT})
        self.assertEqual(inputs[1]["facts"][0]["id"], 1)
        self.assertEqual(inputs[2]["pains"][2]["id"], 3)
        self.assertEqual(inputs[2]["blockers"], JOURNEY.model_dump()["blockers"])
        for data in inputs[1:]:
            self.assertNotIn("transcript", data)
            self.assertNotIn("noise", data)

    @patch("analyzer.OpenAI")
    def test_only_noise(self, client):
        parse = client.return_value.responses.parse
        noise = EVIDENCE.noise[:1]
        parse.return_value = Mock(output_parsed=Extraction(facts=[], noise=noise), status="completed")
        _, journey, backlog = analyze(noise[0].quote, "test")
        self.assertFalse(journey.pains or backlog.cards)
        parse.assert_called_once()

    @patch("analyzer.OpenAI")
    def test_no_pains_keeps_blockers(self, client):
        parse = client.return_value.responses.parse
        only_blockers = JOURNEY.model_copy(update={"pains": []})
        parse.side_effect = [Mock(output_parsed=item, status="completed")
                             for item in (EVIDENCE, only_blockers)]
        _, journey, backlog = analyze(TRANSCRIPT, "test")
        self.assertEqual(journey.blockers, JOURNEY.blockers)
        self.assertFalse(backlog.cards)
        self.assertEqual(parse.call_count, 2)

    @patch("analyzer.OpenAI")
    def test_reject_unverified_quotes(self, client):
        parse = client.return_value.responses.parse
        parse.return_value = Mock(output_parsed=EVIDENCE, status="completed")
        with self.assertRaises(ValueError):
            analyze("Другой разговор", "test")
        parse.assert_called_once()

    def test_bounds_and_links(self):
        with self.assertRaises(ValidationError):
            Pain.model_validate({**JOURNEY.pains[0].model_dump(), "severity": 11})
        with self.assertRaises(ValueError):
            JOURNEY.check_sources(Extraction(facts=[], noise=[]))
        with self.assertRaises(ValueError):
            BACKLOG.check_sources(JOURNEY.model_copy(update={"pains": JOURNEY.pains[:1]}))

    def test_files(self):
        self.assertEqual(read_txt(TRANSCRIPT.encode("utf-8-sig")), TRANSCRIPT)
        for data in (b"\xff", b"a\x00b", b"a" * 60_001):
            with self.assertRaises(ValueError):
                read_txt(data)

        table = backlog_table(JOURNEY, BACKLOG)
        rows = list(csv.DictReader(io.StringIO(csv_bytes(table).decode("utf-8-sig"))))
        self.assertEqual(len(rows), len(BACKLOG.cards))
        self.assertIn(BACKLOG.cards[0].acceptance_criteria[-1], rows[0]["Acceptance Criteria"])
        self.assertEqual(rows[0]["Факты"], "Ф7, Ф8, Ф9")
        table.loc[0, "Задача"] = "=1+1"
        self.assertIn("'=1+1", csv_bytes(table).decode())
        report = report_md(TRANSCRIPT, "Демо", sections(*RESULT))
        for text in (*TABS, EVIDENCE.noise[0].quote, JOURNEY.blockers[0].question,
                     BACKLOG.cards[0].job_story, TRANSCRIPT.splitlines()[-1]):
            self.assertIn(text, report)


class InterfaceTest(unittest.TestCase):
    @patch.dict(os.environ, OPENAI_API_KEY="")
    @patch("analyzer.OpenAI")
    def test_demo_and_validation(self, client):
        app = AppTest.from_file(APP, default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertEqual(tuple(tab.label for tab in app.tabs), TABS)
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertEqual(len(app.dataframe[0].value), 3)
        app.toggle[0].set_value(False).run()
        self.assertFalse(app.tabs)
        app.button[0].click().run()
        self.assertTrue(app.warning)
        client.assert_not_called()

    @patch.dict(os.environ, OPENAI_API_KEY="test")
    @patch("analyzer.analyze", return_value=RESULT)
    def test_live_session(self, analyze_mock):
        app = AppTest.from_file(APP, default_timeout=20).run()
        app.toggle[0].set_value(False).run()
        app.text_area[0].set_value(TRANSCRIPT).run()
        app.button[0].click().run()
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.tabs), 3)
        analyze_mock.assert_called_once()
        app.text_area[0].set_value("Другое интервью").run()
        self.assertFalse(app.get("download_button"))
        self.assertFalse(app.tabs)
