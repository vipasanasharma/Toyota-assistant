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
from backend.llm import chat_stream
from backend.sessions import (
    DEMO_EMPLOYEES,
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

@app.post("/api/login")
async def login(body: LoginRequest, response: Response):
    emp = EMPLOYEES_BY_ID.get(body.employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    session = create_session(emp.employee_id)
    response = JSONResponse({
        "employee_id": emp.employee_id,
        "name": emp.name,
        "first_name": emp.first_name,
        "role": emp.role,
        "initials": emp.initials,
        "allowed_services": list(emp.allowed_services),
    })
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
    emp = EMPLOYEES_BY_ID[session.employee_id]
    return {
        "employee_id": emp.employee_id,
        "name": emp.name,
        "first_name": emp.first_name,
        "role": emp.role,
        "initials": emp.initials,
        "allowed_services": list(emp.allowed_services),
    }


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "mcp_reachable": mcp_client.healthy,
        "tools_discovered": mcp_client.tool_count,
    }


@app.get("/api/suggestions")
async def suggestions(request: Request, language: Literal['en', 'ja'] = 'en'):
    session = _get_session_from_cookie(request)
    employee = EMPLOYEES_BY_ID[session.employee_id]
    by_service = {
        "stock": ("How much employee cash has been posted to my shareholding plan?",
                  "持株制度に計上された従業員資金はいくらですか？"),
        "pension": ("What is my corporate pension account balance?",
                    "企業年金口座の残高はいくらですか？"),
        "wellness": ("What financial wellness education resources are available to me?",
                     "利用できる金融教育資料を教えてください。"),
        "custody": ("Show my trust and custody statement.",
                    "信託・資産管理の明細を表示してください。"),
        "equity": ("What equity grants do I have, and when do they vest?",
                   "保有している株式報酬と権利確定時期を教えてください。"),
    }
    language_index = 0 if language == 'en' else 1
    questions = [by_service[service][language_index]
                 for service in employee.allowed_services if service in by_service]
    if "stock" in employee.allowed_services:
        stock_question = ("How many shares do I own in the Toyota employee shareholding plan?"
                          if language == 'en' else "Toyota従業員持株制度で何株保有していますか？")
        questions.insert(1, stock_question)
    return {
        "suggestions": questions
    }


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
            }
            for e in DEMO_EMPLOYEES
        ]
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
        async for chunk in chat_stream(recent, employee_id, language=body.language,
                                       allowed_services=list(emp.allowed_services)):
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
