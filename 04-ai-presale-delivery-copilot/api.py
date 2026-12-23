"""Local REST API; review and MCP write are separate from draft generation."""
import time
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from schemas import PresaleRequest, Approval
from economics import estimate
from generator import demo, live, validate_evidence
from mcp_client import invoke
from store import save_draft, get_draft, review

async def health(request: Request):
    return JSONResponse({"status": "ok", "service": "AI Presale & Delivery Copilot"})

async def propose(request: Request):
    try:
        req = PresaleRequest.model_validate(await request.json())
        started = time.monotonic()
        result, trace = await invoke("search_knowledge", {"query": req.request, "limit": 4})
        sources = result["sources"]
        if not sources:
            return JSONResponse({"error": "Нет релевантных источников. Уточните задачу; черновик не создан."}, status_code=422)
        content = demo(req, sources) if req.mode == "demo" else await live(req, sources)
        validate_evidence(content, sources)
        payload = {"request": req.model_dump(mode="json"), "content": content.model_dump(mode="json"),
                   "economics": estimate(req), "sources": sources, "mcp_trace": trace,
                   "elapsed_seconds": round(time.monotonic() - started, 2)}
        proposal_id = save_draft(payload)
        return JSONResponse(get_draft(proposal_id), status_code=201)
    except ValidationError as exc:
        return JSONResponse({"error": "Некорректные поля запроса", "details": exc.errors(include_url=False, include_context=False, include_input=False)}, status_code=422)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except Exception:
        return JSONResponse({"error": "Ошибка интеграции или модели. Проверьте конфигурацию API."}, status_code=502)

async def approve(request: Request):
    try:
        decision = Approval.model_validate(await request.json())
        draft = review(decision.proposal_id, decision.approved, decision.reviewer)
        if not decision.approved:
            return JSONResponse({"proposal_id": decision.proposal_id, "status": "rejected", "task": None})
        result, trace = await invoke("create_delivery_task", {"proposal_id": decision.proposal_id})
        return JSONResponse({"proposal_id": decision.proposal_id, "status": draft["status"], **result, "mcp_trace": trace})
    except ValidationError as exc:
        return JSONResponse({"error": "Некорректное решение", "details": exc.errors(include_url=False, include_context=False, include_input=False)}, status_code=422)
    except KeyError:
        return JSONResponse({"error": "Черновик не найден"}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception:
        return JSONResponse({"error": "Не удалось создать задачу. Повторите согласование с тем же ID."}, status_code=502)

async def detail(request: Request):
    try:
        return JSONResponse(get_draft(request.path_params["proposal_id"]))
    except KeyError:
        return JSONResponse({"error": "Черновик не найден"}, status_code=404)

app = Starlette(routes=[
    Route("/health", health),
    Route("/api/presale", propose, methods=["POST"]),
    Route("/api/approval", approve, methods=["POST"]),
    Route("/api/proposals/{proposal_id}", detail, methods=["GET"]),
])

