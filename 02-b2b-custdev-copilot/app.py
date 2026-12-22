import os
import re

import pandas as pd
import streamlit as st
from openai import AuthenticationError, OpenAIError, RateLimitError

from analyzer import MAX_CHARS, analyze
from demo_data import BACKLOG, EVIDENCE, JOURNEY, TRANSCRIPT

TITLE = "B2B CustDev & Discovery Copilot"
TABS = ("Факты vs Вода", "Карта болей и блокеров", "Готовый бэклог")
COLUMNS = ["ID", "Задача", "Боль", "Этап", "Severity", "Частота", "Факты",
           "User Story", "Job Story", "Acceptance Criteria"]


def md(text):
    """Показываем текст интервью и модели как обычный текст внутри Markdown."""
    line = " ".join(text.split())
    return re.sub(r"([\\*_\x60#<>|\[\]~$!])", r"\\\1", line)


def refs(item):
    return ", ".join(f"Ф{i}" for i in item.fact_ids)


def backlog_table(journey, backlog):
    rows = []
    for i, card in enumerate(backlog.cards, 1):
        pain = journey.pains[card.pain_id - 1]
        rows.append([
            f"US-{i:02}", card.title, f"Б{card.pain_id} · {pain.problem}", pain.stage,
            pain.severity, pain.frequency, refs(pain), card.user_story, card.job_story,
            "\n".join(f"{n}. {ac}" for n, ac in enumerate(card.acceptance_criteria, 1)),
        ])
    return pd.DataFrame(rows, columns=COLUMNS)


def csv_bytes(table):
    def safe_cell(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    return table.map(safe_cell).to_csv(index=False).encode("utf-8-sig")


def sections(evidence, journey, backlog):
    facts = [
        f"**Ф{i} · {item.kind}**  \n{md(item.finding)}\n\n> {md(item.quote)}"
        for i, item in enumerate(evidence.facts, 1)
    ]
    noise = [
        f"**{item.kind}**\n\n> {md(item.quote)}\n\n{md(item.reason)}"
        for item in evidence.noise
    ]
    pains = [
        f"**Б{i} · {md(p.stage)} · Severity {p.severity}/10**\n\n"
        f"#### {md(p.problem)}\n\n{md(p.impact)}\n\n"
        f"**Частота** — {md(p.frequency)}  \n**Основание** — {refs(p)}"
        for i, p in enumerate(journey.pains, 1)
    ]
    blockers = [
        f"**{md(b.stakeholder)} · {b.status} · {refs(b)}**\n\n"
        f"{md(b.objection)}\n\n*Вопрос для проверки* — {md(b.question)}"
        for b in journey.blockers
    ]
    cards = []
    for i, card in enumerate(backlog.cards, 1):
        pain = journey.pains[card.pain_id - 1]
        checks = "\n".join(f"- [ ] {md(ac)}" for ac in card.acceptance_criteria)
        cards.append(
            f"#### US-{i:02} · {md(card.title)}\n\n"
            f"Б{card.pain_id} · {md(pain.stage)} · Severity {pain.severity}/10 · {refs(pain)}\n\n"
            f"**User Story**  \n{md(card.user_story)}\n\n"
            f"**Job Story**  \n{md(card.job_story)}\n\n"
            f"**Acceptance Criteria**\n\n{checks}"
        )
    return [
        [("Опыт и сигналы покупки", facts), ("Что не подтверждает спрос", noise)],
        [("Барьеры по этапам", pains), ("Блокеры сделки", blockers)],
        [("Карточки для разработки", cards)],
    ]


def report_md(transcript, note, groups):
    parts = [f"# {TITLE}", note]
    for tab, group in zip(TABS, groups):
        parts.append(f"## {tab}")
        for heading, items in group:
            parts.append(f"### {heading}")
            parts.extend(items or ["Недостаточно данных."])
    parts.append("## Исходная транскрибация")
    parts.append("\n".join("    " + line for line in transcript.splitlines()))
    return "\n\n".join(parts) + "\n"


def read_txt(data):
    if len(data) > 4 * MAX_CHARS + 3:
        raise ValueError("Файл слишком большой.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Сохраните .txt в кодировке UTF-8.") from None
    if "\x00" in text or len(text) > MAX_CHARS:
        raise ValueError("Нужен текстовый файл UTF-8 до 60 000 символов.")
    return text.strip()


def live_report():
    key = os.getenv("OPENAI_API_KEY") or st.sidebar.text_input("OpenAI API key", type="password")
    st.sidebar.caption("До трёх запросов к OpenAI за запуск. Действуют тарифы API.")
    st.caption("Обезличьте данные перед отправкой в OpenAI. Сохраните метки говорящих и суммы, важные для анализа.")
    upload = st.file_uploader("Загрузите .txt · UTF-8 · до 60 000 символов", type=["txt"])
    if upload is None:
        transcript = st.text_area("Или вставьте транскрибацию", height=220, max_chars=MAX_CHARS,
                                  placeholder="Интервьюер: Что произошло в последний раз?\nКлиент: …").strip()
    else:
        try:
            transcript = read_txt(upload.getvalue())
        except ValueError as exc:
            st.session_state.pop("report", None)
            st.error(str(exc))
            st.stop()
        with st.expander(f"Проверить текст · {len(transcript):,} символов"):
            st.text(transcript)

    previous, result = st.session_state.get("report", (None, None))
    if previous != transcript:
        st.session_state.pop("report", None)
        result = None
    if st.button("Запустить анализ", type="primary"):
        st.session_state.pop("report", None)
        result = None
        if not transcript or not key.strip():
            st.warning("Добавьте текст интервью и укажите ключ OpenAI.")
        else:
            status = st.empty()
            try:
                result = analyze(transcript, key.strip(), status.info)
                st.session_state.report = (transcript, result)
            except AuthenticationError:
                st.error("Проверьте ключ OpenAI.")
            except RateLimitError:
                st.error("Проверьте квоту OpenAI или повторите запрос позже.")
            except OpenAIError:
                st.error("Ошибка OpenAI. Проверьте сеть и доступ к выбранной модели.")
            except ValueError:
                st.error("Не удалось проверить структуру ответа, цитаты или связи. Повторите анализ.")
            finally:
                status.empty()
    if result is None:
        st.stop()
    return transcript, result


def main():
    st.set_page_config(page_title=TITLE, layout="wide")
    st.sidebar.header("Режим работы")
    demo = st.sidebar.toggle("Demo Mode", value=True)
    st.title(TITLE)
    if demo:
        st.sidebar.caption("Готовый пример без API. Выключите Demo Mode для своего интервью.")
        st.subheader("Как завод согласует цены и где теряет маржу")
        with st.expander("Исходное интервью · коммерческий директор · 15 минут"):
            st.text(TRANSCRIPT)
        transcript, result = TRANSCRIPT, (EVIDENCE, JOURNEY, BACKLOG)
    else:
        transcript, result = live_report()

    evidence, journey, backlog = result
    note = ("Вымышленное интервью" if demo else "Анализ OpenAI") + (
        " · Факты приведены со слов клиента. Оценки Severity и решения требуют проверки."
    )
    st.caption(note)
    metrics = [("Факты", len(evidence.facts)), ("Боли", len(journey.pains)),
               ("Блокеры", len(journey.blockers)), ("Задачи", len(backlog.cards))]
    for col, (label, count) in zip(st.columns(4), metrics):
        col.metric(label, count, border=True)

    table = backlog_table(journey, backlog)
    groups = sections(*result)
    st.sidebar.header("Экспорт")
    st.sidebar.download_button("Скачать бэклог (.csv)", csv_bytes(table), "backlog.csv",
                               "text/csv", type="primary", disabled=table.empty)
    st.sidebar.download_button("Скачать полный отчёт (.md)", report_md(transcript, note, groups),
                               "custdev-report.md", "text/markdown")
    st.sidebar.caption("Полный отчёт включает исходную транскрибацию.")

    tabs = st.tabs(TABS)
    tabs[0].caption("Номера Ф1, Ф2… связывают выводы с цитатами клиента.")
    tabs[1].caption("Severity от 1 (неудобство) до 10 (потери или остановка сделки). Частота указана со слов клиента.")
    if not table.empty:
        tabs[2].dataframe(table, hide_index=True, width="stretch",
                          column_order=["ID", "Задача", "Этап", "Severity", "Факты"],
                          column_config={"Задача": st.column_config.TextColumn(width="large")})
    for tab, group in zip(tabs, groups):
        columns = tab.columns([3, 2]) if len(group) == 2 else [tab]
        for container, (heading, items) in zip(columns, group):
            container.subheader(heading)
            if not items:
                container.info("Недостаточно данных.")
            for body in items:
                container.container(border=True).markdown(body)


if __name__ == "__main__":
    main()
