"""Interactive demo for local REST or a published n8n webhook."""
import json
import os
from pathlib import Path
import httpx
import streamlit as st

st.set_page_config(page_title="AI Presale & Delivery Copilot", page_icon="📋", layout="wide")
st.title("AI Presale & Delivery Copilot")
st.caption("Запрос B2B → RAG → требования и экономика → согласование → MCP-задача")
example = json.loads(Path(__file__).with_name("demo_request.json").read_text(encoding="utf-8"))
channel = st.sidebar.radio("Маршрут", ["REST API", "n8n webhook"])
direct = st.sidebar.text_input("REST API", os.environ.get("PRESALE_API_URL", "http://127.0.0.1:8000")).rstrip("/")
n8n = st.sidebar.text_input("n8n webhook base", os.environ.get("N8N_WEBHOOK_URL", "http://127.0.0.1:5678/webhook")).rstrip("/")
mode = st.sidebar.radio("Режим", ["demo", "live"], help="Live использует ключ API на стороне сервера; демо без ключа.")
st.sidebar.info("Данные вымышлены. Не вводите секреты и персональные данные.")

def post(action, body):
    path = {"presale": "/api/presale", "approval": "/api/approval"} if channel == "REST API" else {"presale": "/presale-request", "approval": "/presale-approval"}
    base = direct if channel == "REST API" else n8n
    response = httpx.post(base + path[action], json=body, timeout=90)
    try:
        data = response.json()
    except Exception:
        raise RuntimeError(f"HTTP {response.status_code}: не получен JSON")
    if response.is_error or (isinstance(data, dict) and "error" in data):
        raise RuntimeError(str(data.get("error", data)))
    return data

with st.form("request"):
    company = st.text_input("Компания", example["company"])
    request = st.text_area("Бизнес-запрос", example["request"], height=130)
    st.subheader("Сценарные входные данные")
    a,b,c = st.columns(3)
    volume = a.number_input("Пакетов в месяц", 1, 100000, example["packages_per_month"])
    manual = b.number_input("Минут вручную", 0.0, 1440.0, float(example["manual_minutes"]))
    assisted = c.number_input("Минут с агентом", 0.0, 1440.0, float(example["assisted_minutes"]))
    a,b,c = st.columns(3)
    hourly = a.number_input("Стоимость часа, ₽", 1.0, 100000.0, float(example["hourly_cost_rub"]))
    sub = b.number_input("Подписка, ₽/мес", 0.0, 100000000.0, float(example["subscription_rub"]))
    impl = c.number_input("Внедрение, ₽", 0.0, 100000000.0, float(example["implementation_rub"]))
    if st.form_submit_button("Сформировать черновик", type="primary"):
        st.session_state.pop("proposal", None)
        st.session_state.pop("decision", None)
        try:
            with st.spinner("Поиск по базе знаний и подготовка черновика..."):
                st.session_state.proposal = post("presale", dict(company=company, request=request, mode=mode,
                    packages_per_month=volume, manual_minutes=manual, assisted_minutes=assisted,
                    hourly_cost_rub=hourly, subscription_rub=sub, implementation_rub=impl))
        except Exception as exc:
            st.error(str(exc))
if "proposal" in st.session_state:
    p = st.session_state.proposal
    st.divider()
    st.subheader("Черновик коммерческого предложения")
    st.write(p["content"]["summary"])
    e = p["economics"]
    x,y,z = st.columns(3)
    x.metric("Месячный эффект, ₽", f"{e['monthly_net_benefit_rub']:,.0f}")
    y.metric("ROI за 1-й год", f"{e['year1_roi_percent']}%" if e["year1_roi_percent"] is not None else "н/д")
    z.metric("Окупаемость внедрения", f"{e['payback_months']} мес." if e["payback_months"] is not None else "Не окупается")
    st.caption(e["assumption"])
    reqs, risks, sources, trace = st.tabs(["Требования", "Риски и вопросы", "Источники RAG", "MCP journal"])
    with reqs:
        for r in p["content"]["requirements"]:
            st.markdown("**" + r["title"] + "**")
            st.write(r["acceptance"])
            st.caption(", ".join(r["source_ids"]))
        st.write(p["content"]["proposal_text"])
    with risks:
        for r in p["content"]["risks"]:
            st.markdown("**" + r["title"] + "**")
            st.write(r["mitigation"])
            st.caption(", ".join(r["source_ids"]))
        for q in p["content"]["discovery_questions"]:
            st.write("• " + q)
    with sources:
        for s in p["sources"]:
            with st.expander(f"{s['id']} · {s['title']} ({s['score']})"):
                st.write(s["excerpt"]); st.caption(s["file"])
    with trace:
        st.json(p["mcp_trace"])
        st.caption(f"Обработка: {p['elapsed_seconds']} с")
    st.download_button("Скачать черновик (JSON)", json.dumps(p, ensure_ascii=False, indent=2), file_name="presale-draft.json", mime="application/json")
    st.subheader("Ручное согласование")
    reviewer = st.text_input("Имя согласующего", "Демо-рецензент")
    st.caption("Только явное подтверждение создаёт задачу. Никаких внешних отправок.")
    x,y = st.columns(2)
    approved = x.button("Согласовать и создать задачу", type="primary")
    rejected = y.button("Отклонить")
    if approved or rejected:
        try:
            st.session_state.decision = post("approval", {"proposal_id": p["proposal_id"], "reviewer": reviewer, "approved": approved})
        except Exception as exc:
            st.error(str(exc))
    if "decision" in st.session_state:
        d = st.session_state.decision
        if d["status"] == "rejected":
            st.info("Черновик отклонён, задача не создана.")
        else:
            st.success("Создана задача " + d["task"]["id"] if d["created"] else "Задача уже существует: " + d["task"]["id"])
            st.json(d["task"])

