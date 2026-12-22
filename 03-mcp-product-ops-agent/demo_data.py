"""Deterministic planner for the bundled Russian-language demo."""

import re

EXAMPLES = {
    "Разобрать падение активации": (
        "Проанализируй падение активации в последнем месяце, сопоставь с релизом "
        "в документации и создай задачу в бэклог."
    ),
    "Сравнить метрики": "Покажи динамику MRR, Churn, активации, CAC и NPS за 6 месяцев.",
    "Найти инцидент": "Найди в документах инцидент INC-42.",
}
TASK = "Проверить перенос подтверждения домена после импорта в Self-serve и измерить активацию за 7 дней"


def period_for(text: str) -> str:
    if match := re.search(r"\b\d{4}-\d{2}\b", text):
        return match[0]
    if re.search(r"6 мес|шесть мес|полгод", text):
        return "last_6_months"
    if re.search(r"3 мес|три мес|квартал", text):
        return "last_3_months"
    return "last_month"


def activation_summary(row: dict) -> str:
    parts = []
    for name, metrics in {"Продукт": row["total"], **row["cohorts"]}.items():
        value = metrics["values"]["activation_pct"]
        change = metrics["delta_mom"]["activation_pct"]
        if value is None:
            continue
        trend = f" ({change:+g} п.п.)" if change is not None else ""
        parts.append(f"{name} — **{value:g}%**{trend}")
    if not parts:
        return "Нет пробных регистраций для расчёта активации."
    return f"Активация за {row['month']}. " + ", ".join(parts) + "."


def metrics_summary(row: dict) -> str:
    values = row["total"]["values"]
    parts = [f"**{row['month']}**"]
    for key, label, unit in [
        ("mrr_rub", "MRR", " ₽"), ("churn_pct", "Отток", "%"),
        ("cac_rub", "CAC", " ₽"), ("nps", "NPS", ""),
    ]:
        value = values[key]
        formatted = f"{value:,}{unit}".replace(",", " ") if value is not None else "—"
        parts.append(f"{label} {formatted}")
    return " · ".join(parts)


async def run_demo(prompt: str, call) -> str:
    text = prompt.casefold()
    write = bool(re.search(r"\b(создай|добавь|запиши|заведи|сохрани)\b", text)
                 and re.search(r"задач|б[эе]клог|гипотез", text)
                 and not re.search(r"\b(не|без)\b", text))
    metrics = re.search(r"метрик|активац|mrr|cac|nps|churn|выручк|отток|динамик|когорт", text)
    docs = re.search(r"документ|релиз|инцидент|roadmap|спецификац|найди|поиск|домен|inc-|df-", text)
    answer = []
    case = False
    row = None
    if metrics:
        result = await call("get_saas_metrics", {"period": period_for(text)})
        row = result["months"][-1]
        if "активац" not in text or re.search(r"метрик|mrr|cac|nps|churn|выручк|отток", text):
            answer.append(metrics_summary(row))
        answer.append(activation_summary(row))
    if docs:
        query = prompt[:500]
        if metrics and "активац" in text:
            query = "активация релиз домен инцидент"
        hits = (await call("search_product_docs", {"query": query}))["matches"]
        if not hits:
            answer.append("В документах нет совпадений. Попробуйте код инцидента или название функции.")
        for hit in hits[:2]:
            source = f"{hit['file']}:{hit['line']}"
            answer.append(f"**{hit['heading']}** · `{source}`\n\n{hit['excerpt']}")
        if (row and row["month"] == "2026-09" and "активац" in text
                and (row["total"]["delta_mom"]["activation_pct"] or 0) < 0
                and {"DF-218", "INC-42"} <= {h["heading"].split()[-1] for h in hits[:2]}):
            case = True
            answer.append(
                "**Гипотеза.** Проверка домена могла помешать первому импорту в Self-serve. "
                "Совпадение по времени не доказывает причину. Сравните воронку Self-serve "
                "до и после релиза, отдельно выделив 4–6 сентября. Затем проверьте "
                "перенос проверки домена в A/B-тесте. Контролируйте долю подтверждённых публикаций."
            )
    if write:
        title = prompt.partition(":")[2].strip() or (TASK if case else prompt.strip())
        result = await call("create_backlog_task", {"title": title, "priority": "P1", "impact_score": 8})
        task = result["task"]
        action = "Создана" if result["created"] else "Уже в бэклоге"
        answer.append(f"**{action} · {task['id']}** — {task['title']} "
                      f"({task['priority']}, влияние {task['impact_score']}/10).")
    return "\n\n".join(answer) or (
        "В Demo Mode я могу показать метрики, найти раздел документа или создать задачу. "
        "Выберите пример выше или напишите «Создай задачу: проверить конверсию импорта»."
    )
