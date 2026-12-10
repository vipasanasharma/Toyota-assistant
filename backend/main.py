"""Toyota Workplace Finance Assistant – FastAPI application."""

from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, Request, Response, HTTPException, Cookie
from fastapi.responses import JSONResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from backend.config import settings
from backend.mcp_client import mcp_client
from backend.harness import run as chat_stream
from backend.sessions import (
    DEMO_EMPLOYEES,
    DEMO_HR,
    EMPLOYEES_BY_ID,
    create_session,
    get_session,
    delete_session,
    clear_conversation,
)

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-22s  %(levelname)-5s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("toyota.main")

# ---------------------------------------------------------------------------
# Mock MCP server launcher
# ---------------------------------------------------------------------------

_mock_process = None


async def _start_mock_mcp():

    global _mock_process
    if not settings.USE_MOCK_MCP:
        return
    logger.info("Starting built-in mock MCP server on port 9000…")
    _mock_process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "mock_nmr_mcp.server",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    # Give the server a moment to start
    await asyncio.sleep(2)
    logger.info("Mock MCP server started (pid %d)", _mock_process.pid)


async def _stop_mock_mcp():
    global _mock_process
    if _mock_process:
        _mock_process.terminate()
        try:
            await asyncio.wait_for(_mock_process.wait(), timeout=5)
        except asyncio.TimeoutError:
            _mock_process.kill()
        logger.info("Mock MCP server stopped")
        _mock_process = None


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await _start_mock_mcp()
    # Initial tool discovery (best effort)
    for attempt in range(3):
        try:
            await mcp_client.refresh_tools(force=True)
            break
        except Exception:
            if attempt < 2:
                logger.warning("Tool discovery attempt %d failed, retrying…", attempt + 1)
                await asyncio.sleep(2)
            else:
                logger.error("Could not discover MCP tools at startup – will retry on first request")
    yield
    await _stop_mock_mcp()


app = FastAPI(title="Toyota Workplace Finance Assistant", lifespan=lifespan)

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    employee_id: str

class ChatRequest(BaseModel):
    message: str
    language: Literal['en', 'ja'] = 'en'

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

SESSION_COOKIE = "toyota_session"

def _get_session_from_cookie(request: Request):
    sid = request.cookies.get(SESSION_COOKIE)
    if not sid:
        raise HTTPException(status_code=401, detail="Not logged in")
    session = get_session(sid)
    if not session:
        raise HTTPException(status_code=401, detail="Session expired")
    return session


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

def _profile_json(emp) -> dict:
    return {
        "employee_id": emp.employee_id,
        "name": emp.name,
        "first_name": emp.first_name,
        "role": emp.role,
        "initials": emp.initials,
        "allowed_services": list(emp.allowed_services),
        "persona": emp.persona,
    }


@app.post("/api/login")
async def login(body: LoginRequest, response: Response):
    emp = EMPLOYEES_BY_ID.get(body.employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Profile not found")
    session = create_session(emp.employee_id)
    response = JSONResponse(_profile_json(emp))
    response.set_cookie(SESSION_COOKIE, session.session_id, httponly=True, samesite="lax")
    return response


@app.post("/api/logout")
async def logout(request: Request, response: Response):
    sid = request.cookies.get(SESSION_COOKIE)
    if sid:
        delete_session(sid)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@app.get("/api/me")
async def me(request: Request):
    session = _get_session_from_cookie(request)
    return _profile_json(EMPLOYEES_BY_ID[session.employee_id])


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "mcp_reachable": mcp_client.healthy,
        "tools_discovered": mcp_client.tool_count,
        "mcp_url": settings.NMR_MCP_URL if not settings.USE_MOCK_MCP else "mock",
        "llm": settings.AWS_MODEL,
    }


def _yen(value) -> str:
    try:
        return f"¥{round(float(value)):,}"
    except (TypeError, ValueError):
        return "—"


def _card(service: str, result) -> dict:
    """Turn one MCP tool result into a compact benefit card (EN + JA)."""
    if not isinstance(result, dict) or "error" in result:
        err = result.get("error", {}) if isinstance(result, dict) else {}
        code = err.get("code") if isinstance(err, dict) else "ERROR"
        return {"service": service, "ok": False, "error_code": code or "ERROR"}
    if service == "stock":
        return {"service": service, "ok": True, "value": f"{float(result.get('shares_held', 0)):,.0f}",
                "unit_en": "shares", "unit_ja": "株",
                "sub_en": f"Uninvested {_yen(result.get('uninvested_cash_jpy'))} · next buy {result.get('plan', {}).get('next_purchase_date', '')}",
                "sub_ja": f"未投資 {_yen(result.get('uninvested_cash_jpy'))}・次回買付 {result.get('plan', {}).get('next_purchase_date', '')}"}
    if service == "nisa":
        return {"service": service, "ok": True, "value": _yen(result.get("market_value_jpy")),
                "sub_en": f"{result.get('nisa_account_id')} · {_yen(result.get('tsumitate_remaining_this_year_jpy'))} quota left",
                "sub_ja": f"{result.get('nisa_account_id')}・今年の残り枠 {_yen(result.get('tsumitate_remaining_this_year_jpy'))}",
                "gain": _yen(result.get("unrealised_gain_jpy"))}
    if service == "pension":
        positions = result.get("positions") or []
        return {"service": service, "ok": True, "value": _yen(result.get("balance_jpy")),
                "sub_en": f"Corporate DC · {len(positions)} funds", "sub_ja": f"企業型DC・{len(positions)}ファンド"}
    if service == "equity":
        upcoming = [v for v in result.get("vesting", []) if v.get("state") != "VESTED"]
        nxt = min(upcoming, key=lambda v: v.get("vest_date", "9999")) if upcoming else None
        return {"service": service, "ok": True,
                "value": f"{sum(v.get('units', 0) for v in upcoming):,}", "unit_en": "units unvested", "unit_ja": "未確定ユニット",
                "sub_en": f"Next vest {nxt['vest_date']} · {nxt['units']} units" if nxt else "No upcoming vesting",
                "sub_ja": f"次回確定 {nxt['vest_date']}・{nxt['units']}ユニット" if nxt else "今後の権利確定なし"}
    if service == "zaikei":
        tax = result.get("tax_free", {})
        return {"service": service, "ok": True, "value": _yen(result.get("total_balance_jpy")),
                "sub_en": f"{len(result.get('accounts', []))} accounts · tax-free room {_yen(tax.get('remaining_jpy'))}",
                "sub_ja": f"{len(result.get('accounts', []))}口座・非課税枠の残り {_yen(tax.get('remaining_jpy'))}"}
    return {"service": service, "ok": True, "value": "—"}


OVERVIEW_TOOLS = (("stock", "stock_get_summary"), ("nisa", "nisa_get_account"), ("pension", "pension_get_account"),
                  ("equity", "equity_get_vesting"), ("zaikei", "zaikei_get_summary"))


@app.get("/api/me/overview")
async def my_overview(request: Request):
    """Employee home cards: parallel direct MCP calls (no LLM) for enrolled services."""
    session = _get_session_from_cookie(request)
    emp = EMPLOYEES_BY_ID[session.employee_id]
    if emp.persona != "employee":
        raise HTTPException(status_code=403, detail="Employees only")
    try:
        await mcp_client.refresh_tools()
    except Exception:
        pass
    wanted = [(s, t) for s, t in OVERVIEW_TOOLS if s in emp.allowed_services]

    async def one(service, tool):
        try:
            return _card(service, await mcp_client.call_tool(tool, {}, emp.employee_id, "employee"))
        except Exception:
            return {"service": service, "ok": False, "error_code": "PROVIDER_UNAVAILABLE"}

    cards = await asyncio.gather(*(one(s, t) for s, t in wanted))
    return {"as_of": "2026-11-26", "cards": list(cards)}


@app.get("/api/hr/overview")
async def hr_overview(request: Request):
    """HR home cards: one direct MCP call (no LLM) to NMR's aggregate overview tool."""
    session = _get_session_from_cookie(request)
    emp = EMPLOYEES_BY_ID[session.employee_id]
    if emp.persona != "hr":
        raise HTTPException(status_code=403, detail="HR only")
    try:
        await mcp_client.refresh_tools()
        result = await mcp_client.call_tool("hr_plan_overview", {}, emp.employee_id, "hr")
    except Exception:
        raise HTTPException(status_code=503, detail="Provider unavailable")
    return result


@app.get("/api/mcp-catalog")
async def mcp_catalog(request: Request):
    """Tools the harness may choose from for this profile (names and services only)."""
    session = _get_session_from_cookie(request)
    emp = EMPLOYEES_BY_ID[session.employee_id]
    try:
        await mcp_client.refresh_tools()
    except Exception:
        pass
    tools = mcp_client.catalog(emp.persona)
    return {"persona": emp.persona, "tools": [{"name": t["name"], "title": t["title"], "service": t["service"]}
                                              for t in tools]}


SUGGESTIONS = {
    "employee": {
        "stock": ("How many shares do I hold in the Toyota shareholding association, and how much incentive have I received?",
                  "持株会で何株保有していて、奨励金はいくら受け取りましたか？"),
        "nisa": ("How much of my NISA quota is left this year? Show my NISA account ID.",
                 "今年のNISA枠はあといくら残っていますか？NISA口座番号も教えてください。"),
        "equity": ("When do my next RSUs vest, and are any stock options exercisable?",
                   "次のRSUの権利確定はいつですか？行使可能なストックオプションはありますか？"),
        "pension": ("Explain my corporate DC contributions, matching and iDeCo options.",
                    "企業型DCの掛金、マッチング拠出、iDeCoについて説明してください。"),
        "zaikei": ("What are my Zaikei savings balances and how much tax-free room is left?",
                   "財形貯蓄の残高と非課税枠の残りを教えてください。"),
        "wellness": ("Which financial seminars are coming up?", "今後の金融セミナーを教えてください。"),
        "_multi": ("Give me a one-page summary of all my workplace benefits.",
                   "すべての職場の福利厚生を1ページで要約してください。"),
    },
    "hr": [
        ("Give me an overview of participation across all our workplace finance plans.",
         "すべての職場金融制度の加入状況の概要を教えてください。"),
        ("How many RSUs and stock options vest in the next 6 months, by month?",
         "今後6か月で権利確定するRSUとストックオプションを月別に教えてください。"),
        ("What is Workplace NISA participation by department, and how much quota will go unused this year?",
         "部署別の職場つみたてNISA加入率と、今年使われないNISA枠を教えてください。"),
        ("Shareholding association participation and average monthly contribution?",
         "持株会の加入率と平均月額拠出額は？"),
        ("Show me Aiko Mori's NISA balance.", "森愛子さんのNISA残高を見せてください。"),
    ],
}


@app.get("/api/suggestions")
async def suggestions(request: Request, language: Literal['en', 'ja'] = 'en'):
    session = _get_session_from_cookie(request)
    employee = EMPLOYEES_BY_ID[session.employee_id]
    index = 0 if language == 'en' else 1
    if employee.persona == "hr":
        return {"suggestions": [q[index] for q in SUGGESTIONS["hr"]]}
    by_service = SUGGESTIONS["employee"]
    order = ("nisa", "stock", "equity", "pension", "zaikei", "wellness")
    questions = [by_service[s][index] for s in order if s in employee.allowed_services]
    if "stock" not in employee.allowed_services:
        questions.append("How many shares do I hold in the shareholding association?" if index == 0
                         else "持株会で何株保有していますか？")
    questions.insert(0, by_service["_multi"][index])
    return {"suggestions": questions[:6]}


@app.get("/api/employees")
async def list_employees():
    return {
        "employees": [
            {
                "employee_id": e.employee_id,
                "name": e.name,
                "first_name": e.first_name,
                "role": e.role,
                "initials": e.initials,
                "allowed_services": list(e.allowed_services),
            }
            for e in DEMO_EMPLOYEES
        ],
        "hr": [
            {"employee_id": e.employee_id, "name": e.name, "first_name": e.first_name,
             "role": e.role, "initials": e.initials}
            for e in DEMO_HR
        ],
    }


@app.post("/api/chat")
async def chat(body: ChatRequest, request: Request):
    session = _get_session_from_cookie(request)
    employee_id = session.employee_id
    emp = EMPLOYEES_BY_ID[employee_id]

    # Ensure tools are available
    try:
        await mcp_client.refresh_tools()
    except Exception:
        logger.warning("Tool refresh failed before chat – using cached tools if any")

    if not mcp_client.tools_for_llm:
        async def error_stream():
            import json
            message = "金融サービスは一時的にご利用いただけません。後ほど再度お試しいただくか、人事部にお問い合わせください。" if body.language == 'ja' else "Your finance services are temporarily unavailable. Please try again later or contact HR."
            yield {"event": "error", "data": json.dumps({"message": message}, ensure_ascii=False)}
            yield {"event": "done", "data": "{}"}
        return EventSourceResponse(error_stream())

    # Add user message to conversation history
    session.messages.append({"role": "user", "content": body.message})

    # Keep conversation manageable (last 20 messages)
    recent = session.messages[-20:]

    async def stream():
        full_response = []
        async for chunk in chat_stream(recent, emp, language=body.language):
            # Collect assistant response text
            if chunk.startswith("event: token"):
                import json as _json
                try:
                    data_line = chunk.split("data: ", 1)[1].split("\n")[0]
                    parsed = _json.loads(data_line)
                    full_response.append(parsed.get("text", ""))
                except Exception:
                    pass
            yield chunk

        # Save assistant response to history
        response_text = "".join(full_response)
        if response_text:
            session.messages.append({"role": "assistant", "content": response_text})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/new-conversation")
async def new_conversation(request: Request):
    session = _get_session_from_cookie(request)
    clear_conversation(session.session_id)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Static frontend files (served last so API routes take priority)
# ---------------------------------------------------------------------------

_frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if _frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")
