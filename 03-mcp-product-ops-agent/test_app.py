"""Offline unit and end-to-end checks. Never write into the sample backlog."""

import asyncio
import json
import os
import shutil
import tempfile
import tomllib
import unittest
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mcp.server.fastmcp.exceptions import ToolError
from streamlit.testing.v1 import AppTest

import mcp_server
from demo_data import EXAMPLES, run_demo
from orchestrator import SERVER, run_turn


class ProductOpsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.server = root / SERVER.name
        shutil.copyfile(SERVER, self.server)
        self.workspace = root / "sample_workspace"
        self.workspace.mkdir()
        for source in ("metrics.csv", "roadmap.md", "release_notes.md"):
            shutil.copyfile(mcp_server.WORKSPACE / source, self.workspace / source)
        self.backlog = self.workspace / "backlog.json"
        workspace = patch.object(mcp_server, "WORKSPACE", self.workspace)
        workspace.start()
        self.addCleanup(workspace.stop)

    def test_weighted_metrics(self):
        rows = mcp_server.get_saas_metrics("last_6_months")["months"]
        self.assertEqual(len(rows), 6)
        self.assertIsNone(rows[0]["total"]["delta_mom"]["activation_pct"])
        self.assertEqual(rows[-2]["total"]["values"]["activation_pct"], 64)
        self.assertEqual(rows[-1]["total"]["values"], {
            "activation_pct": 52, "churn_pct": 2.9, "nps": 35,
            "mrr_rub": 10550000, "cac_rub": 19875,
        })
        self.assertEqual(rows[-1]["total"]["delta_mom"]["activation_pct"], -12)
        self.assertEqual(rows[-1]["cohorts"]["Self-serve"]["delta_mom"]["activation_pct"], -15)
        self.assertEqual(mcp_server.get_saas_metrics("2026-07")["months"], rows[3:4])
        with self.assertRaises(ValueError):
            mcp_server.get_saas_metrics("2020-03")

    def test_search(self):
        for query, source in [("INC-42", "release_notes.md"), ("эксперимент", "roadmap.md"),
                              ("релиз 2.8", "release_notes.md")]:
            hit = mcp_server.search_product_docs(query)["matches"][0]
            self.assertEqual(hit["file"], source)
            lines = (self.workspace / source).read_text(encoding="utf-8").splitlines()
            self.assertIn(hit["heading"], lines[hit["line"] - 1])
            self.assertIn(query.lower(), hit["heading"].lower())
        self.assertFalse(mcp_server.search_product_docs("zzz")["matches"])

    def test_backlog_idempotency_and_corruption(self):
        first = mcp_server.create_backlog_task("Проверить импорт", "P1", 8)
        second = mcp_server.create_backlog_task("  проверить   импорт ", "P2", 7)
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["task"], second["task"])
        self.backlog.write_text("[", encoding="utf-8")
        with self.assertRaises(ValueError):
            mcp_server.create_backlog_task("Вторая", "P1", 5)
        self.assertEqual(self.backlog.read_text(encoding="utf-8"), "[")

    def test_demo_respects_negation(self):
        call = AsyncMock()
        asyncio.run(run_demo("Пока не создавай задачу в бэклоге", call))
        call.assert_not_awaited()

    def test_invalid_mcp_arguments_are_rejected(self):
        for priority, score in [("P5", 8), ("P1", 11), ("P1", 0), ("P1", 2.5)]:
            with self.subTest(priority=priority, score=score), self.assertRaises(ToolError):
                asyncio.run(mcp_server.mcp.call_tool("create_backlog_task", {
                    "title": "Проверка", "priority": priority, "impact_score": score,
                }))
        self.assertFalse(self.backlog.exists())

    def test_templates_match(self):
        root = SERVER.parent
        claude = json.loads((root / "claude_desktop_config.json").read_text(encoding="utf-8"))
        codex = tomllib.loads((root / "codex_config_example.toml").read_text(encoding="utf-8"))
        for key in ("command", "args"):
            self.assertEqual(claude["mcpServers"]["product_ops"][key],
                             codex["mcp_servers"]["product_ops"][key])

    def test_streamlit_demo_over_stdio(self):
        with patch("orchestrator.run_turn", partial(run_turn, server=self.server)):
            app = AppTest.from_file(str(SERVER.with_name("app.py")), default_timeout=60).run()
            app.chat_input[0].set_value(next(iter(EXAMPLES.values()))).run()
            self.assertFalse(app.exception or app.error)
            turn = app.session_state["Demo Mode"][0]
            self.assertEqual([x["name"] for x in turn["log"]],
                             ["get_saas_metrics", "search_product_docs", "create_backlog_task"])
            for fragment in ("-12 п.п.", "Гипотеза", "INC-42", "DF-218", "OPS-001"):
                self.assertIn(fragment, turn["answer"])
            self.assertEqual(len(json.loads(self.backlog.read_text(encoding="utf-8"))), 1)
            app.run()
            self.assertEqual(len(app.expander), 3)
            self.assertEqual(len(app.dataframe), 1)
            self.assertFalse(app.exception)

    def test_live_function_loop_without_api(self):
        fn = SimpleNamespace(type="function_call", name="get_saas_metrics",
                             arguments='{"period":"last_month"}', call_id="abc")
        create = AsyncMock(side_effect=[
            SimpleNamespace(output=[fn]), SimpleNamespace(output=[], output_text="52%"),
        ])
        with patch("orchestrator.AsyncOpenAI") as sdk:
            sdk.return_value.__aenter__.return_value.responses.create = create
            answer = asyncio.run(run_turn("Покажи метрики", lambda *args: None,
                                          server=self.server, api_key="test"))
        self.assertEqual(answer, "52%")
        request = create.await_args.kwargs
        self.assertFalse(request["store"])
        self.assertEqual({t["name"] for t in request["tools"]}, {"get_saas_metrics", "search_product_docs"})
        output = request["input"][-1]
        self.assertEqual(output["call_id"], "abc")
        self.assertEqual(json.loads(output["output"])["months"][0]["total"]["values"]["activation_pct"], 52)
        self.assertFalse(self.backlog.exists())

    def test_streamlit_write_permission_is_single_use(self):
        run = AsyncMock(return_value="Готово")
        with patch.dict(os.environ, OPENAI_API_KEY="test"), patch("orchestrator.run_turn", run):
            app = AppTest.from_file(str(SERVER.with_name("app.py")), default_timeout=30).run()
            app.radio[0].set_value("Live Mode").run()
            app.toggle[0].set_value(True).run()
            app.chat_input[0].set_value("Создай задачу").run()
            self.assertFalse(app.exception or app.error)
            self.assertTrue(run.await_args.kwargs["allow_write"])
            self.assertFalse(app.toggle[0].value)
            app.chat_input[0].set_value("Покажи метрики").run()
            self.assertFalse(run.await_args.kwargs["allow_write"])


if __name__ == "__main__":
    unittest.main()
