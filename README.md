# Product Manager, Business Analyst & AI Agents Architect

Портфолио проектов на стыке продуктовой стратегии, бизнес-анализа и разработки ИИ-агентов. Каждый проект показывает путь от бизнес-задачи до работающего прототипа и проверяемых гипотез.

[01 · От идеи к стратегии](./01-b2b-saas-product-copilot/README.md) · [02 · От интервью к бэклогу](./02-b2b-custdev-copilot/README.md) · [03 · От метрик к гипотезе](./03-mcp-product-ops-agent/README.md) · [04 · От запроса к согласованию](./04-ai-presale-delivery-copilot/README.md)

## 01 · [B2B SaaS Discovery & Strategy Copilot](./01-b2b-saas-product-copilot/README.md)

Streamlit-приложение превращает идею B2B SaaS в краткий продуктовый документ. Три агента анализируют клиента, определяют границы MVP и проверяют аргументы в пользу покупки.

**Демо без ключа** — тендерный помощник для среднего производственного бизнеса. На примере можно проверить, сколько времени должен экономить завод, чтобы оправдать подписку, и какие вопросы задать коммерческому директору.

[Запуск и архитектура](./01-b2b-saas-product-copilot/README.md) · [Агенты и схемы](./01-b2b-saas-product-copilot/agents.py) · [Демо-кейс](./01-b2b-saas-product-copilot/demo_data.py)

## 02 · [B2B CustDev & Discovery Copilot](./02-b2b-custdev-copilot/README.md)

Streamlit-приложение разбирает интервью или звонок продаж по методу «Спроси маму», группирует боли по этапам клиентского пути и выявляет препятствия для сделки. От каждой карточки бэклога можно вернуться к цитатам клиента.

**Демо без ключа** — 15 минут с коммерческим директором завода. Разберите, почему после изменения скидки завод недополучил 180 000 ₽ валовой прибыли и как этого избежать при согласовании КП. Скачайте бэклог с критериями приёмки в CSV или весь отчёт в Markdown.

[Запуск и архитектура](./02-b2b-custdev-copilot/README.md) · [Анализ и схемы](./02-b2b-custdev-copilot/analyzer.py) · [Демо-интервью](./02-b2b-custdev-copilot/demo_data.py)

## 03 · [MCP Product Ops & Analytics Orchestrator](./03-mcp-product-ops-agent/README.md)

ИИ-агент через Model Context Protocol читает локальные метрики B2B SaaS, ищет изменения в документации и записывает гипотезу в бэклог. В Streamlit видны аргументы и ответы каждого инструмента. Тот же сервер можно подключить к Claude Desktop и Codex CLI.

**Демо без ключа** — в сентябре активация DealFlow снизилась с 64% до 52%. Сравните когорты, найдите релиз и инцидент, а затем поставьте задачу на проверку гипотезы.

[Запуск и архитектура](./03-mcp-product-ops-agent/README.md) · [MCP-сервер](./03-mcp-product-ops-agent/mcp_server.py) · [Данные и документы](./03-mcp-product-ops-agent/sample_workspace/)

## 04 · [AI Presale & Delivery Copilot](./04-ai-presale-delivery-copilot/README.md)

Гибридная B2B-автоматизация: n8n Webhook и REST API, поиск по базе знаний через MCP (лексический RAG), Structured Outputs, сценарная оценка ROI и ручное согласование. После утверждения MCP создаёт единственную связанную задачу внедрения в SQLite.

**Демо без ключа** — запрос вымышленного завода на тендерного помощника. Сравните трудозатраты и стоимость пилота, проверьте требования и источники, согласуйте черновик и создайте задачу. REST/MCP-путь проверен тестами; n8n workflow подготовлен к импорту.

[Запуск и архитектура](./04-ai-presale-delivery-copilot/README.md) · [n8n Workflow](./04-ai-presale-delivery-copilot/n8n/presale-delivery.json) · [MCP-сервер](./04-ai-presale-delivery-copilot/mcp_server.py) · [Демо](./04-ai-presale-delivery-copilot/demo_request.json)

## Компетенции

| Направление | Как проявляется в проектах |
| --- | --- |
| Product Management | Сегментация, приоритизация MoSCoW, Time-to-Value, тарифы и юнит-экономика |
| Business Analysis | ICP, JTBD, Lean Canvas, CJM, блокеры закупки, User Story, Job Story и критерии приёмки |
| AI Agents Architecture | Специализация агентов, передача контекста, Structured Outputs, Pydantic и вызов инструментов через MCP |
| AI Automation & Presale | n8n, Webhook, REST, RAG, MCP, сценарная экономика, human-in-the-loop, идемпотентность |
| Startup & Vibe Coding | Быстрая сборка MVP на Python и Streamlit, тесты, CustDev и критерии отказа от гипотез |
