# AI Presale & Delivery Copilot

[← Портфолио](../README.md)

Прототип гибридной автоматизации B2B-пресейла: запрос клиента → n8n Webhook → REST → поиск по источникам (RAG через реальный MCP) → структурированный черновик требований, рисков и КП → сценарная экономика → ручное согласование → задача внедрения через MCP.

Все компании, документы и числа в демо вымышлены. Это локальный MVP, не коммерческое внедрение и не генератор юридически обязательных предложений.

## Демо за минуту

Кейс: завод обрабатывает 40 тендерных пакетов в месяц. Сценарий предполагает 90 минут ручного разбора и 40 минут с ассистентом, 1 200 ₽/час, подписку 30 000 ₽/мес. и внедрение 60 000 ₽. Тогда расчётный валовой эффект — 40 000 ₽/мес., чистый — 10 000 ₽/мес., окупаемость внедрения — 6 месяцев, ROI первого года — 14,29%. Это **гипотеза** экономии рабочего времени, не фактическое сокращение ФОТ.

1. В Streamlit нажмите «Сформировать черновик».
2. Проверьте требования, критерии приёмки, риски, вопросы и документы с ID `KB-xx`.
3. Уточните экономические предположения; сравните отрицательную экономику, если время работы не сокращается.
4. Нажмите «Согласовать и создать задачу» только после проверки. Повторный вызов для того же ID вернёт существующую задачу. Отклонение не создаёт задачу.
5. Скачайте черновик в JSON.

## Архитектура

```mermaid
flowchart TD
    UI[Streamlit / REST caller] --> WH[n8n Webhook /presale-request]
    UI -->|Прямой локальный режим| API[Python REST API]
    WH -->|HTTP Request| API
    API -->|MCP tools/list + tools/call · stdio| MCP[FastMCP]
    MCP --> KB[TF-IDF retrieval · локальные Markdown]
    KB --> MCP
    MCP --> API
    API --> O[Demo deterministic / OpenAI Structured Outputs]
    API --> E[Python · ROI / Payback]
    O --> P[SQLite · pending draft]
    E --> P
    P --> H[Human review]
    H -->|Явное решение| A[n8n /presale-approval или REST]
    A --> API
    API -->|Только approved| MCP
    MCP --> T[SQLite · уникальная задача]
```

- **RAG:** прозрачный локальный TF-IDF с cosine similarity, 5 Markdown-документов. Поиск реально выполняется инструментом MCP `search_knowledge`; в Live Mode извлечённые фрагменты подаются LLM как контекст. Не используется векторная БД или эмбеддинги — это компактный лексический RAG для демонстрации.
- **Demo Mode:** генерация правиловая, не имитирует выполненный LLM-вызов; поиск, арифметика, проверка источников, SQLite и MCP настоящие.
- **Live Mode:** OpenAI Responses API + Pydantic Structured Outputs. Источники проверяются по ID; отсутствие совпадений, неизвестные ссылки и ошибки моделей блокируют публикацию черновика.
- **Human-in-the-loop:** API фиксирует явное решение; MCP-инструмент сам проверяет статус в SQLite, уникальный ключ `proposal_id` исключает повторную запись. Это локальная логика согласования, не корпоративная авторизация.
- **n8n:** импортируемый workflow из двух независимых webhook-цепочек (черновик и решение), REST вызовы к Python API. Публичный доступ не предусмотрен.

## Локальный запуск без n8n и без ключа

Python 3.11+.

Windows PowerShell:

```powershell
cd 04-ai-presale-delivery-copilot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Во втором терминале:

```powershell
cd 04-ai-presale-delivery-copilot
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8504
```

Откройте http://localhost:8504, маршрут REST API, режим demo. Для Linux/macOS активируйте `.venv/bin/activate` и используйте `python -m …`.

### REST без Streamlit

```powershell
$draft = Invoke-RestMethod -Uri http://127.0.0.1:8000/api/presale -Method Post -ContentType 'application/json; charset=utf-8' -Body (Get-Content .\demo_request.json -Raw -Encoding UTF8)
$draft | ConvertTo-Json -Depth 10
$decision = @{ proposal_id=$draft.proposal_id; approved=$true; reviewer='Demo reviewer' } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/approval -Method Post -ContentType 'application/json; charset=utf-8' -Body $decision
```

При `approved=$false` задача не создаётся. Повторное согласование того же ID идемпотентно; противоположное решение возвращает 409. Изменения сохраняются в локальной SQLite, в Git не попадают.

## n8n + Docker Compose

Нужны Docker Engine / Docker Desktop и Compose.

```powershell
docker compose up --build -d
```

1. Откройте http://localhost:5678; настройте локальную учётную запись в n8n.
2. Импортируйте `n8n/presale-delivery.json` через меню Import from File. Сохраните и активируйте/опубликуйте workflow, чтобы production webhook заработали.
3. Откройте http://localhost:8501, выберите «n8n webhook». Для контейнера Streamlit адрес по умолчанию — `http://n8n:5678/webhook`.
4. Для PowerShell с хоста используйте production URL `http://127.0.0.1:5678/webhook/presale-request` и `.../presale-approval` вместо REST URL в примере выше.
5. Если n8n установлен отдельно на хосте, измените адреса обоих HTTP Request nodes с `http://presale-api:8000` на `http://127.0.0.1:8000`.

`docker compose down` остановит сервисы и сохранит именованные тома. По умолчанию все опубликованные порты привязаны к localhost. Docker и n8n на машине сборки не установлены: JSON workflow проверяется статически, импорт и выполнение в реальном n8n предстоит проверить после установки. Прямой REST/MCP-путь запускается независимо.

## Live Mode

Перед запуском API задайте `OPENAI_API_KEY` и, при необходимости, `OPENAI_MODEL`. Для Docker Compose передайте переменные среды через локальный .env, не коммитьте ключ. Выберите live в Streamlit. Запрос и выбранные фрагменты отправляются в OpenAI, `store=False`; используйте только обезличенные данные. API-ключ не нужен MCP-серверу.

## Контракты и проверка

| Endpoint | Вход | Результат |
| --- | --- | --- |
| POST /api/presale | компания, запрос, параметры объёма/трудозатрат/стоимости, demo/live | ID, pending, требования, риски, источники, экономика, trace |
| POST /api/approval | proposal_id, approved, reviewer | approved/rejected, задача и created |
| GET /api/proposals/{id} | ID | данные сохранённого черновика |
| GET /health | — | статус API |

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_app
```

Тесты проверяют формулы и отрицательную экономику, источники и валидацию ссылок, полный REST/MCP-цикл с временной SQLite, запрет записи без согласования, отклонение, идемпотентность, режим без ключа и структуру n8n workflow. Live-генерация требует ключа и отдельно не выполняется в тестах.

## Бизнес-ценность, ограничения и следующие шаги

- Для PM/аналитика — требования, acceptance criteria, источники, согласование, backlog.
- Для коммерческой роли — гипотеза ROI, Payback, коммерческие блокеры, вопросы ЛПР и границы пилота.
- Для технической роли — n8n/Webhook/REST, RAG, MCP over stdio, Structured Outputs, SQLite, тесты.
- MVP не подключён к 1С/CRM, не имеет аутентификации для боевого доступа и не отправляет КП. Для production нужны RBAC, TLS, внешний журнал аудита, управляемое хранение секретов и проверка безопасности. Для валидации эффекта — реальные обезличенные пилотные замеры качества и времени.

Источники технической документации: [n8n Webhook](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/), [HTTP Request](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

