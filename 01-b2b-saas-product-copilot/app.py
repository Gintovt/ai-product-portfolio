import os
import streamlit as st
from openai import AuthenticationError, OpenAIError, RateLimitError

from agents import STAGES, run
from demo_data import IDEA, ANALYSIS, STRATEGY, CRITIQUE


def render(data, level=3):
    lines = []
    for key, value in data.items():
        name = key.replace("_", " ")
        if isinstance(value, dict):
            lines.extend(["#" * level + " " + name, render(value, level + 1)])
        elif isinstance(value, list):
            lines.append("#" * level + " " + name)
            for item in value:
                if isinstance(item, dict):
                    lines.append(render(item, level + 1))
                    lines.append("---")
                else:
                    lines.append("- " + item)
        else:
            lines.append(f"**{name}** — {value}")
    return "\n\n".join(lines)


st.set_page_config(page_title="Discovery Copilot", layout="wide")
st.sidebar.header("Режим работы")
demo = st.sidebar.toggle("Demo Mode", value=True)
st.title("B2B SaaS Discovery & Strategy Copilot")
if demo:
    st.sidebar.caption("Готовый кейс · без запросов к API")
    st.subheader("Тендерный помощник для заводов")
    st.write(IDEA)
    idea = IDEA
    results = [ANALYSIS, STRATEGY, CRITIQUE]
else:
    key = os.getenv("OPENAI_API_KEY") or st.sidebar.text_input("OpenAI API key", type="password")
    st.sidebar.caption("Три последовательных запроса к OpenAI. Используйте обезличенные данные.")
    idea = st.text_area("Какую задачу клиента решает ваш продукт?", max_chars=5000,
                        placeholder="Опишите клиента, текущий процесс и идею решения…").strip()
    if st.button("Запустить анализ", type="primary"):
        st.session_state.pop("report", None)
        if not key or not idea:
            st.warning("Введите идею и укажите ключ OpenAI.")
        else:
            bar = st.progress(0)

            def progress(i):
                bar.progress(i / 3, text=f"{i + 1}/3 · {STAGES[i][0]}")

            try:
                st.session_state.report = (idea, run(idea, key, progress))
            except AuthenticationError:
                st.error("Проверьте ключ OpenAI.")
            except RateLimitError:
                st.error("Достигнут лимит OpenAI. Проверьте квоту или повторите позже.")
            except (OpenAIError, ValueError):
                st.error("Не удалось получить полный отчёт. Проверьте сеть, доступ к модели и формулировку идеи.")
            finally:
                bar.empty()
    previous, results = st.session_state.get("report", (None, None))
    if idea != previous:
        st.stop()

note = ("Демонстрационные данные" if demo else "Оценки ИИ") + " · Гипотезы требуют проверки."
st.caption(note)
metrics = results[1].Юнит_экономика.metrics()
for col, (label, value) in zip(st.columns(len(metrics)), metrics.items()):
    col.metric(label, f"{value:,.2f}".rstrip("0").rstrip(".").replace(",", " "), border=True)

titles = [f"0{i} · {stage[0]}" for i, stage in enumerate(STAGES, 1)]
brief = ["# Product Strategy & PRD Brief", note, idea, "## SaaS-метрики", render(metrics)]
for tab, title, result in zip(st.tabs(titles), titles, results):
    body = render(result.model_dump())
    tab.markdown(body)
    brief.extend(["## " + title, body])

st.sidebar.download_button("Скачать PRD Brief (.md)", "\n\n".join(brief),
                           "product-strategy.md", "text/markdown", type="primary")
