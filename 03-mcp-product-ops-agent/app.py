"""Run with python -m streamlit run app.py."""

import asyncio
import os
import sys

import pandas as pd
import streamlit as st
from openai import OpenAIError

from demo_data import EXAMPLES
from orchestrator import run_turn

STEPS = {
    "get_saas_metrics": "Сравнение метрик по когортам",
    "search_product_docs": "Поиск в документах продукта",
    "create_backlog_task": "Запись задачи в бэклог",
}
COLUMNS = {
    "mrr_rub": "MRR, ₽", "churn_pct": "Churn, %", "activation_pct": "Активация, %",
    "cac_rub": "CAC, ₽", "nps": "NPS",
}


def show_metrics(months):
    last = months[-1]
    if len(months) > 1:
        st.caption("Активация по месяцам, %")
        series = {
            row["month"]: {name: entry["values"]["activation_pct"]
                           for name, entry in {"Продукт": row["total"], **row["cohorts"]}.items()}
            for row in months
        }
        st.line_chart(pd.DataFrame.from_dict(series, orient="index"), height=200)
        st.caption("Метрики продукта")
        st.dataframe(pd.DataFrame({r["month"]: r["total"]["values"] for r in months}).T.rename(columns=COLUMNS))
    st.caption(f"Когорты · {last['month']} · в скобках изменение за месяц в ₽, п.п. или пунктах NPS")

    def format_value(value, delta):
        if value is None:
            return "—"
        change = f" ({delta:+,})" if delta is not None else ""
        return f"{value:,}{change}".replace(",", " ")

    table = {}
    for name, item in {"Продукт": last["total"], **last["cohorts"]}.items():
        table[name] = {label: format_value(item["values"][key], item["delta_mom"][key])
                       for key, label in COLUMNS.items()}
    st.dataframe(pd.DataFrame.from_dict(table, orient="index"))


def show_result(turn):
    for step in turn["log"]:
        if step["name"] == "get_saas_metrics" and "months" in (step["result"] or {}):
            show_metrics(step["result"]["months"])
    if turn.get("error"):
        st.error(turn["error"])
    elif "answer" in turn:
        st.markdown(turn["answer"])
    else:
        st.warning("Запрос прерван. Перед повтором проверьте журнал и бэклог.")


def describe_result(data):
    if "months" in data:
        months = data["months"]
        return f"Месяцев в выборке — {len(months)}. Последний месяц — {months[-1]['month']}."
    if "matches" in data:
        return f"Найдено разделов — {len(data['matches'])}."
    if "task" in data:
        action = "Создана задача" if data["created"] else "Найдена существующая задача"
        return f"{action} {data['task']['id']}."
    return "Ошибка инструмента"


def show_step(step):
    name = step["name"]
    result = step["result"]
    with st.expander(f"{STEPS[name]} · {name}", expanded=result is None):
        st.caption("Аргументы")
        st.json(step["args"])
        if result is not None:
            st.caption(describe_result(result))
            st.json(result, expanded=1)


def explain_error(exc):
    while isinstance(exc, ExceptionGroup):
        exc = exc.exceptions[0]
    if isinstance(exc, OpenAIError):
        return f"OpenAI · {type(exc).__name__}. Проверьте ключ, доступ к модели, лимиты и подключение."
    if isinstance(exc, TimeoutError):
        return "Время ожидания MCP истекло. Проверьте журнал и состояние бэклога."
    if isinstance(exc, (ValueError, RuntimeError)):
        return str(exc)
    return f"Ошибка {type(exc).__name__}. Проверьте окружение Python и файлы sample_workspace."


def execute(turn, **options):
    log = turn["log"]
    with st.status("Подключаю локальный MCP-сервер…", expanded=True) as status:
        def report(name, args, data):
            if data is None:
                status.update(label=STEPS[name])
                log.append({"name": name, "args": args, "result": None})
                st.markdown(f"**{len(log)} · {STEPS[name]}** · `{name}`")
                st.json(args)
            else:
                log[-1]["result"] = data
                st.caption(describe_result(data))
                st.json(data, expanded=1)
                status.update(label="Обрабатываю результат…")

        try:
            # Streamlit can use a selector loop on Windows. stdio requires subprocess support.
            factory = asyncio.ProactorEventLoop if sys.platform == "win32" else None
            with asyncio.Runner(loop_factory=factory) as runner:
                turn["answer"] = runner.run(run_turn(turn["prompt"], report, **options))
        except Exception as exc:
            turn["error"] = explain_error(exc)
            status.update(label="Выполнение прервано", state="error", expanded=True)
        else:
            status.update(label=f"Журнал MCP · вызовов {len(log)}", state="complete", expanded=False)
    show_result(turn)


def consume_permission():
    st.session_state.write_this_turn = st.session_state.get("write_next", False)
    st.session_state.write_next = False


def main():
    st.set_page_config(page_title="DealFlow · Product Ops", page_icon="📊", layout="wide")
    with st.sidebar:
        st.subheader("Оркестратор")
        mode = st.radio("Режим", ["Demo Mode", "Live Mode"])
        demo = mode == "Demo Mode"
        turns = st.session_state.setdefault(mode, [])
        api_key = None
        model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        if demo:
            st.caption("Локальный сценарий без OpenAI. Явная команда создания записывает задачу в backlog.json.")
        else:
            api_key = os.getenv("OPENAI_API_KEY") or st.text_input("OpenAI API key", type="password")
            st.caption(f"{model} · Запрос, история и результаты инструментов отправляются в OpenAI.")
            st.toggle("Разрешить одну запись со следующим запросом", key="write_next")
        if st.button("Очистить диалог"):
            turns.clear()
        st.divider()
        st.caption("MCP · stdio · sample_workspace")
        for tool in STEPS:
            st.code(tool, language=None)

    st.caption("DEALFLOW   /   PRODUCT OPERATIONS")
    st.title("MCP Product Ops & Analytics Orchestrator")
    st.write("Сравните когорты, найдите связанный релиз и поставьте задачу на проверку гипотезы.")
    disabled = not demo and not api_key.strip()
    if disabled:
        st.info("Укажите ключ в боковой панели или выберите Demo Mode.")
    prompt = None
    for column, (label, example) in zip(st.columns(len(EXAMPLES)), EXAMPLES.items()):
        if column.button(label, help=example, disabled=disabled, width="stretch", on_click=consume_permission):
            prompt = example
    if not turns and not prompt:
        st.info(f"Первый пример · {next(iter(EXAMPLES.values()))}")
    for turn in turns:
        st.chat_message("user").write(turn["prompt"])
        with st.chat_message("assistant"):
            for step in turn["log"]:
                show_step(step)
            show_result(turn)

    typed = st.chat_input("Спросите о метриках, релизах или бэклоге", disabled=disabled,
                          max_chars=3000, on_submit=consume_permission)
    prompt = (typed or prompt or "").strip()
    if not prompt or disabled:
        return
    history = []
    for old in turns[-5:]:
        if "answer" in old:
            history.extend([{"role": "user", "content": old["prompt"]},
                            {"role": "assistant", "content": old["answer"]}])
    st.chat_message("user").write(prompt)
    turn = {"prompt": prompt, "log": []}
    turns.append(turn)
    with st.chat_message("assistant"):
        execute(turn, api_key=api_key, model=model, history=history,
                allow_write=st.session_state.pop("write_this_turn", False))


if __name__ == "__main__":
    main()
