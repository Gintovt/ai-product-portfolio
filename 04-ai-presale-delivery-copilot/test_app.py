import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from starlette.testclient import TestClient
from schemas import PresaleRequest, DraftContent
from economics import estimate
from knowledge import retrieve
from generator import demo, validate_evidence
from mcp_client import invoke
from api import app

DEMO = json.loads(Path(__file__).with_name("demo_request.json").read_text(encoding="utf-8"))

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.env = patch.dict(os.environ, {"PRESALE_DB": str(Path(self.temp.name) / "test.sqlite3"), "OPENAI_API_KEY": ""})
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.temp.cleanup()

    def test_economics(self):
        e = estimate(PresaleRequest.model_validate(DEMO))
        self.assertEqual(e["monthly_gross_savings_rub"], 40000)
        self.assertEqual(e["monthly_net_benefit_rub"], 10000)
        self.assertEqual(e["payback_months"], 6)
        self.assertEqual(e["break_even_minutes_per_package"], 37.5)
        self.assertEqual(e["year1_roi_percent"], 14.29)
        negative = estimate(PresaleRequest.model_validate({**DEMO, "assisted_minutes": 100}))
        self.assertIsNone(negative["payback_months"])

    def test_rag_citations(self):
        sources = retrieve(DEMO["request"])
        self.assertGreaterEqual(len(sources), 3)
        content = demo(PresaleRequest.model_validate(DEMO), sources)
        validate_evidence(content, sources)
        bad = content.model_dump()
        bad["requirements"][0]["source_ids"] = ["KB-FAKE"]
        with self.assertRaises(ValueError):
            validate_evidence(DraftContent.model_validate(bad), sources)
        self.assertEqual(retrieve("zxqv nomatch"), [])

    def make_draft(self):
        response = self.client.post("/api/presale", json=DEMO)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_e2e_mcp_review(self):
        draft = self.make_draft()
        pid = draft["proposal_id"]
        self.assertEqual(draft["status"], "pending")
        self.assertEqual(draft["mcp_trace"][1]["name"], "search_knowledge")
        with self.assertRaises(ValueError):
            asyncio.run(invoke("create_delivery_task", {"proposal_id": pid}))
        payload = {"proposal_id": pid, "approved": True, "reviewer": "QA"}
        decision = self.client.post("/api/approval", json=payload)
        self.assertEqual(decision.status_code, 200, decision.text)
        result = decision.json()
        self.assertTrue(result["created"])
        self.assertEqual(result["task"]["proposal_id"], pid)
        repeated = self.client.post("/api/approval", json=payload).json()
        self.assertFalse(repeated["created"])
        self.assertEqual(repeated["task"]["id"], result["task"]["id"])
        self.assertEqual(self.client.post("/api/approval", json={**payload, "approved": False}).status_code, 409)

    def test_reject_and_validate(self):
        pid = self.make_draft()["proposal_id"]
        result = self.client.post("/api/approval", json={"proposal_id": pid, "approved": False, "reviewer": "QA"})
        self.assertEqual(result.json()["status"], "rejected")
        self.assertIsNone(result.json()["task"])
        with self.assertRaises(ValueError):
            asyncio.run(invoke("create_delivery_task", {"proposal_id": pid}))
        self.assertEqual(self.client.post("/api/presale", json={**DEMO, "packages_per_month": 0}).status_code, 422)
        self.assertEqual(self.client.post("/api/presale", json={**DEMO, "request": "zxqv zzyy ppqq"}).status_code, 422)

    def test_live_requires_key(self):
        self.assertEqual(self.client.post("/api/presale", json={**DEMO, "mode": "live"}).status_code, 422)

    def test_workflow_contract(self):
        flow = json.loads((Path(__file__).parent / "n8n" / "presale-delivery.json").read_text(encoding="utf-8"))
        self.assertEqual(len(flow["nodes"]), 4)
        names = {node["name"] for node in flow["nodes"]}
        for start, targets in flow["connections"].items():
            self.assertIn(start, names)
            for target in targets["main"][0]:
                self.assertIn(target["node"], names)
        webhooks = [n for n in flow["nodes"] if n["type"] == "n8n-nodes-base.webhook"]
        self.assertEqual({n["parameters"]["path"] for n in webhooks}, {"presale-request", "presale-approval"})
        self.assertEqual({n["parameters"]["responseMode"] for n in webhooks}, {"lastNode"})

if __name__ == "__main__":
    unittest.main()

