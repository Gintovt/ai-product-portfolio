"""DealFlow MCP server. Only MCP messages may go to stdout."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Any, Literal

import pandas as pd
from filelock import FileLock
from mcp.server.fastmcp import FastMCP
from pydantic import Field

WORKSPACE = Path(__file__).resolve().parent / "sample_workspace"
mcp = FastMCP("Product Ops & Analytics")
WINDOWS = {"last_month": 1, "last_3_months": 3, "last_6_months": 6}


def calculate(rows: pd.DataFrame) -> dict:
    totals = rows.drop(columns=["month", "cohort"]).sum()

    def ratio(numerator, denominator, scale=100):
        return round(float(numerator / denominator * scale), 2) if denominator else None

    return {
        "mrr_rub": int(totals.mrr_rub),
        "churn_pct": ratio(totals.churned, totals.accounts_start),
        "activation_pct": ratio(totals.activated, totals.trials),
        "cac_rub": ratio(totals.spend_rub, totals.new_paid, 1),
        "nps": ratio(totals.promoters - totals.detractors, totals.nps_responses),
    }


def snapshot(rows: pd.DataFrame, previous: pd.DataFrame) -> dict:
    values = calculate(rows)
    baseline = calculate(previous) if not previous.empty else {}
    delta = {
        key: round(value - baseline[key], 2)
        if value is not None and baseline.get(key) is not None else None
        for key, value in values.items()
    }
    return {"values": values, "delta_mom": delta}


@mcp.tool()
def get_saas_metrics(period: str) -> dict[str, Any]:
    """Метрики по месяцам и когортам. period = last_month, last_3_months,
    last_6_months или YYYY-MM. Последний месяц определяется по CSV.
    delta_mom — изменение к предыдущему месяцу в рублях, п.п. или пунктах NPS.
    """
    frame = pd.read_csv(WORKSPACE / "metrics.csv")
    months = sorted(frame.month.unique().tolist())
    if not months or frame.duplicated(["month", "cohort"]).any():
        raise ValueError("В CSV нужны уникальные пары месяца и когорты.")
    if period in WINDOWS:
        selected = months[-WINDOWS[period]:]
    elif period in months:
        selected = [period]
    else:
        raise ValueError(f"Допустимые периоды: {', '.join([*WINDOWS, *months])}")

    series = []
    for month in selected:
        previous_month = str(pd.Period(month, freq="M") - 1)
        current = frame[frame.month == month]
        previous = frame[frame.month == previous_month]
        series.append({
            "month": month,
            "previous_month": previous_month if not previous.empty else None,
            "total": snapshot(current, previous),
            "cohorts": {
                name: snapshot(group, previous[previous.cohort == name])
                for name, group in current.groupby("cohort")
            },
        })
    return {"period": period, "months": series}


def keywords(text: str) -> set[str]:
    words = re.findall(r"\d+\.\d+|[\w-]+", text.lower().replace("ё", "е"))
    # Совпадение по началу длинных слов покрывает «активация» и «активации».
    return {word[:5] if word.isalpha() else word for word in words
            if len(word) >= 3 and word not in {"как", "что", "для", "про", "или", "при", "это"}}


@mcp.tool()
def search_product_docs(query: Annotated[str, Field(min_length=1, max_length=500)]) -> dict[str, Any]:
    """Ищи в Markdown по ключевым словам, дате YYYY-MM-DD или коду инцидента.
    Возвращает до пяти разделов с именем файла и номером строки заголовка.
    """
    terms = keywords(query)
    matches = []
    for path in sorted(WORKSPACE.glob("*.md")):
        if path.is_symlink():
            continue
        doc = path.read_text(encoding="utf-8")
        for section in re.finditer(r"^(#{1,6} [^\n]+)\n?(.*?)(?=^#{1,6} |\Z)", doc, re.M | re.S):
            heading = section[1].lstrip("# ")
            body = section[2].strip()
            score = 2 * len(terms & keywords(heading)) + len(terms & keywords(body))
            score += len(terms & keywords(path.stem))
            if score:
                matches.append({
                    "file": path.name, "line": doc.count("\n", 0, section.start()) + 1,
                    "heading": heading, "excerpt": body[:900], "score": score,
                })
    matches.sort(key=lambda hit: (hit["score"], hit["line"]), reverse=True)
    return {"query": query, "matches": matches[:5]}


@mcp.tool()
def create_backlog_task(
    title: Annotated[str, Field(min_length=1, max_length=200)],
    priority: Literal["P0", "P1", "P2", "P3"],
    impact_score: Annotated[int, Field(ge=1, le=10, strict=True)],
) -> dict[str, Any]:
    """Сохрани задачу по явной просьбе пользователя. P0 — срочно, P3 — низкий
    приоритет. Impact от 1 до 10. Повтор заголовка возвращает прежнюю задачу.
    """
    title = " ".join(title.split())
    if not title:
        raise ValueError("Нужен непустой заголовок.")
    path = WORKSPACE / "backlog.json"
    with FileLock(WORKSPACE / "backlog.lock", timeout=5):
        tasks = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        if not isinstance(tasks, list):
            raise ValueError("В backlog.json ожидается массив задач.")
        for task in tasks:
            if task["title"].casefold() == title.casefold():
                return {"created": False, "task": task}
        last_id = max((int(t["id"].removeprefix("OPS-")) for t in tasks), default=0)
        task = {
            "id": f"OPS-{last_id + 1:03d}", "title": title,
            "priority": priority, "impact_score": impact_score,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        tasks.append(task)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=WORKSPACE,
            prefix="backlog.", suffix=".tmp", delete=False,
        ) as temp:
            json.dump(tasks, temp, ensure_ascii=False, indent=2)
        Path(temp.name).replace(path)
        return {"created": True, "task": task}


if __name__ == "__main__":
    mcp.run(transport="stdio")
