"""Agentic MCP harness: route → select tools → execute (parallel) → verify → compose.

Every stage emits an SSE ``trace`` event so the UI can show how the agent used NMR's MCP
server. Identity is never chosen by the model: the session's employee (or HR principal)
is attached server-side to every MCP call, and NMR makes the final access decision.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, AsyncGenerator

from backend import llm_provider
from backend.config import settings
from backend.mcp_client import mcp_client

logger = logging.getLogger("toyota.harness")

SERVICE_LABELS = {
    "stock": "Shareholding association", "pension": "Corporate DC pension", "equity": "Equity compensation",
    "custody": "Trust & custody", "wellness": "Financial wellness", "nisa": "Workplace NISA",
    "zaikei": "Zaikei savings", "overview": "Plan overview",
}
KEYWORDS = {
    "stock": ("share", "stock", "持株", "association", "株数", "shareholding"),
    "pension": ("pension", " dc", "dc ", "ideco", "retire", "年金", "matching", "マッチング", "401"),
    "equity": ("rsu", "psu", "option", "vest", "grant", "株式報酬", "権利確定", "ストックオプション"),
    "custody": ("custody", "dividend", "信託", "配当", "corporate action", "split"),
    "wellness": ("seminar", "education", "benefit", "calculator", "セミナー", "金融教育", "save "),
    "nisa": ("nisa", "ニーサ", "つみたて", "quota", "tsumitate", "枠"),
    "zaikei": ("zaikei", "財形", "housing saving", "asset-formation"),
    "overview": ("overview", "summary", "participation", "headcount", "全体", "all plans"),
}

ROUTER_PROMPT = """You are the tool-selection router of an agentic MCP harness for workplace finance.
Pick the smallest set of MCP tools that can answer the user's latest message, and a short plan.

Persona: {persona_desc}
{eligibility}
Available MCP tools (name [service] title: description):
{catalog}

Rules:
- Choose only tool names from the list. Prefer 1-4 tools; choose tools from several services if the question spans them.
- If the message is a greeting, a follow-up that needs no new data, or out of scope, return an empty tools list.
- Never choose tools to look up a different person; identity is fixed by the platform.
Respond with JSON only, no prose:
{{"intent": "<short intent>", "services": ["..."], "tools": ["..."], "plan": ["step 1", "step 2"], "needs_data": true}}"""

EMPLOYEE_PROMPT = """You are the Toyota Workplace Finance Assistant for {name} ({role}).
Data comes from your plan provider NMR through MCP tools; records are as of 26 November 2026. All amounts are JPY.

How to answer:
- Use ONLY figures returned by tools. Never invent numbers, dates, IDs or balances. If you calculate (e.g. remaining = limit - used), show the calculation.
- Format money as ¥1,234,567. Format dates like 1 April 2027. Use Markdown: bold key figures, small tables for lists.
- Explain Japanese plan terms briefly when helpful: Workplace Tsumitate NISA (annual tsumitate quota ¥1.2M, growth ¥2.4M, lifetime ¥18M), 持株会 incentive, corporate DC matching contributions, iDeCo / iDeCo+, Zaikei (財形) tax-free limits.
- Include the NISA account ID when discussing the NISA account.
- If a tool returns an error, explain it plainly and do not retry: SERVICE_ACCESS_DISABLED or MCP_ACCESS_DISABLED → "Toyota has temporarily turned off assistant access to this service"; INSUFFICIENT_PERMISSIONS → "your profile is not enrolled in this plan"; *_NOT_FOUND → no account on record. Suggest contacting HR or the NMR portal.
- Do not give personalised investment or tax advice; you may explain rules and the employee's own numbers.
- Never discuss other employees. Keep answers concise and warm."""

HR_PROMPT = """You are the Toyota HR Benefits Insights assistant for the HR benefits team.
Data comes from the plan provider NMR through aggregate-only MCP tools (hr_*); records are as of 26 November 2026. All amounts are JPY.

How to answer:
- Use ONLY figures returned by tools. If you calculate, show the calculation.
- Present aggregates clearly (tables for breakdowns) and finish with 1-3 practical HR insights or actions
  (e.g. communication campaigns where NISA quota will go unused, departments with low shareholding participation, upcoming vesting load).
- Format money as ¥1,234,567.
- Privacy: you cannot see or reveal any individual's data. If asked about a named employee or an individual account, decline and offer the aggregate view instead. Values marked "suppressed" are hidden because the group is too small.
- If a tool returns SERVICE_ACCESS_DISABLED or MCP_ACCESS_DISABLED, explain that external access to that plan is currently turned off in the provider's access controls.
- Do not give investment or tax advice."""

LANG_JA = ("\n\nRespond in natural, professional Japanese. Keep proper nouns, fund names and account identifiers unchanged. "
           "Preserve all financial values and dates exactly.")
LANG_EN = "\n\nRespond in English."


def sse(event: str, data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str) if not isinstance(data, str) else data
    return f"event: {event}\ndata: {payload}\n\n"


# ---------------------------------------------------------------- router

def _keyword_route(question: str, catalog: list[dict]) -> list[str]:
    q = f" {question.lower()} "
    services = [s for s, words in KEYWORDS.items() if any(w in q for w in words)]
    picked = [t["name"] for t in catalog if t["service"] in services]
    return picked[:6]


def _parse_json(text: str) -> dict | None:
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        value = json.loads(text[start:i + 1])
                        if isinstance(value, dict):
                            return value
                    except json.JSONDecodeError:
                        break
                    break
        start = text.find("{", start + 1)
    return None


async def route(question: str, history: list[dict], persona: str, profile, catalog: list[dict],
                language: str = "en") -> dict:
    lines = "\n".join(f"- {t['name']} [{t['service']}] {t['title']}: {t['description']}" for t in catalog)
    if persona == "hr":
        persona_desc = "Corporate HR benefits team (aggregate plan statistics only)."
        eligibility = ""
    else:
        persona_desc = f"Employee {profile.name} ({profile.role})."
        eligibility = ("Services this employee is enrolled in: " + ", ".join(profile.allowed_services) +
                       ". If they ask about another service, still select its tool: the provider makes the final eligibility decision.")
    system = ROUTER_PROMPT.format(persona_desc=persona_desc, eligibility=eligibility, catalog=lines)
    if language == "ja":
        system += "\nWrite the intent and plan values in natural Japanese (tool names stay as listed)."
    context = llm_provider.history_to_messages(history[-6:]) or [{"role": "user", "content": [{"text": question}]}]
    names = {t["name"] for t in catalog}
    try:
        result = await llm_provider.converse(system, context, max_tokens=600)
        parsed = _parse_json(result["text"])
        if parsed is None:
            logger.warning("Router returned unparseable output: %r", result["text"][:300])
            parsed = {}
        tools = [t for t in parsed.get("tools", []) if t in names]
        decision = {"intent": parsed.get("intent", ""), "plan": parsed.get("plan", [])[:5],
                    "tools": tools, "needs_data": bool(tools), "method": "llm-router", "usage": result.get("usage", {})}
        if not tools:
            # Fail safe: never answer a finance question without data just because routing was unclear.
            fallback = _keyword_route(question, catalog)
            if fallback:
                decision.update(tools=fallback, needs_data=True, method="keyword-fallback")
    except Exception:
        logger.exception("Router failed; using keyword fallback")
        tools = _keyword_route(question, catalog)
        decision = {"intent": "keyword match", "plan": [], "tools": tools, "needs_data": bool(tools),
                    "method": "keyword-fallback", "usage": {}}
    decision["services"] = sorted({mcp_client.meta(t)["service"] for t in decision["tools"]})
    return decision


# ---------------------------------------------------------------- verifier

_NUM = re.compile(r"(?<![\w.])¥?\s?(\d{1,3}(?:,\d{3})+|\d{4,})(?:\.\d+)?(?![\w])")


def _numbers_in_text(text: str) -> list[int]:
    found = []
    for match in _NUM.finditer(text):
        value = int(match.group(1).replace(",", ""))
        if 1990 <= value <= 2100 and "," not in match.group(1):
            continue  # a year
        found.append(value)
    return found


def _numbers_in_data(data: Any, out: set[int]) -> None:
    if isinstance(data, bool):
        return
    if isinstance(data, (int, float)):
        out.add(int(round(data)))
    elif isinstance(data, str):
        for raw in re.findall(r"\d[\d,]*(?:\.\d+)?", data):
            try:
                out.add(int(round(float(raw.replace(",", "")))))
            except ValueError:
                pass
    elif isinstance(data, dict):
        for v in data.values():
            _numbers_in_data(v, out)
    elif isinstance(data, list):
        for v in data:
            _numbers_in_data(v, out)


def verify(answer: str, results: list[Any]) -> dict:
    source: set[int] = set()
    for r in results:
        _numbers_in_data(r, source)
    big = [n for n in source if n >= 100]
    derived = set(source)
    if len(big) <= 400:
        for i, a in enumerate(big):
            derived.add(a * 12)
            for b in big[i + 1:]:
                derived.update((a + b, abs(a - b)))
    claimed = _numbers_in_text(answer)
    unmatched = sorted({n for n in claimed if n not in derived and not any(abs(n - s) <= 1 for s in source)})
    return {"checked": len(claimed), "matched": len(claimed) - sum(1 for n in claimed if n in unmatched),
            "unmatched": unmatched[:10]}


# ---------------------------------------------------------------- executor

def _summarise(result: Any) -> tuple[bool, str | None, str | None, str]:
    if isinstance(result, dict) and "error" in result:
        err = result["error"] if isinstance(result["error"], dict) else {"message": str(result["error"])}
        return False, err.get("code") or "ERROR", err.get("request_id"), err.get("message", "")[:140]
    request_id = result.get("_nmr_request_id") if isinstance(result, dict) else None
    keys = [k for k in result.keys() if not k.startswith("_")][:6] if isinstance(result, dict) else []
    return True, None, request_id, ", ".join(keys)


async def _run_tool(tool_use: dict, profile, persona: str) -> tuple[dict, Any, float]:
    start = time.time()
    try:
        result = await mcp_client.call_tool(tool_use["name"], tool_use.get("input") or {}, profile.employee_id, persona)
    except Exception as exc:  # network / timeout
        logger.error("MCP tool %s failed: %s", tool_use["name"], exc)
        result = {"error": {"code": "PROVIDER_UNAVAILABLE", "message": "The provider did not respond."}}
    return tool_use, result, (time.time() - start) * 1000


async def run(history: list[dict], profile, language: str = "en") -> AsyncGenerator[str, None]:
    try:
        async for chunk in _run(history, profile, language):
            yield chunk
    except Exception as exc:
        logger.exception("Harness failed")
        yield sse("trace", {"stage": "error", "message": type(exc).__name__})
        yield sse("error", {"message": "The assistant is temporarily unavailable. Please try again."
                            if language == "en" else "アシスタントは一時的に利用できません。もう一度お試しください。"})
        yield sse("done", {})


async def _run(history: list[dict], profile, language: str = "en") -> AsyncGenerator[str, None]:
    persona = profile.persona
    started = time.time()
    llm_calls, tools_called, in_tok, out_tok = 0, 0, 0, 0
    question = history[-1]["content"] if history else ""

    def add_usage(usage: dict):
        nonlocal in_tok, out_tok, llm_calls
        llm_calls += 1
        in_tok += usage.get("inputTokens", 0)
        out_tok += usage.get("outputTokens", 0)

    try:
        await mcp_client.refresh_tools()
    except Exception:
        logger.warning("Tool refresh failed; using cached tools")
    catalog = mcp_client.catalog(persona)
    yield sse("trace", {"stage": "start", "persona": persona, "catalog_size": len(catalog),
                        "mcp_server": "NMR Workplace Finance", "model": settings.AWS_MODEL})

    # 1. Route / select tools ------------------------------------------------
    yield sse("status", {"text": "Planning which NMR services to use…" if language == "en" else "利用するサービスを選んでいます…"})
    t0 = time.time()
    decision = await route(question, history, persona, profile, catalog, language)
    add_usage(decision.pop("usage", {}))
    yield sse("trace", {"stage": "route", **decision, "ms": round((time.time() - t0) * 1000),
                        "tool_titles": {t: mcp_client.meta(t)["title"] for t in decision["tools"]}})

    selected = mcp_client.tools_for(decision["tools"])
    tools = llm_provider.to_bedrock_tools(selected) if selected else None
    system = (HR_PROMPT if persona == "hr" else EMPLOYEE_PROMPT.format(name=profile.name, role=profile.role))
    system += LANG_JA if language == "ja" else LANG_EN
    messages = llm_provider.history_to_messages(history[-12:])
    results: list[Any] = []
    answer = ""

    # 2. Execute (tool loop, parallel calls) -----------------------------------
    for step in range(settings.MAX_TOOL_ITERATIONS):
        response = await llm_provider.converse(system, messages, tools=tools, max_tokens=1800)
        add_usage(response["usage"])
        if not response["tool_uses"]:
            answer = response["text"]
            break
        messages.append(response["message"])
        for tu in response["tool_uses"]:
            meta = mcp_client.meta(tu["name"])
            yield sse("trace", {"stage": "tool_start", "id": tu["toolUseId"], "tool": tu["name"], "title": meta["title"],
                                "service": meta["service"], "step": step + 1,
                                "args": {k: v for k, v in (tu.get("input") or {}).items() if k != "auth_token"}})
        label = ", ".join(SERVICE_LABELS.get(mcp_client.meta(t["name"])["service"], "records") for t in response["tool_uses"])
        yield sse("status", {"text": f"Calling NMR MCP · {label}…" if language == "en" else f"NMR MCPを呼び出し中 · {label}…"})
        outcomes = await asyncio.gather(*(_run_tool(tu, profile, persona) for tu in response["tool_uses"]))
        tool_results = []
        for tu, result, ms in outcomes:
            tools_called += 1
            ok, code, request_id, summary = _summarise(result)
            results.append(result)
            yield sse("trace", {"stage": "tool_end", "id": tu["toolUseId"], "tool": tu["name"], "ok": ok,
                                "error_code": code, "request_id": request_id, "summary": summary, "ms": round(ms)})
            payload = result if isinstance(result, dict) else {"result": result}
            payload = {k: v for k, v in payload.items() if k != "_nmr_request_id"}
            tool_results.append({"toolResult": {"toolUseId": tu["toolUseId"], "content": [{"json": payload}],
                                                "status": "success" if ok else "error"}})
        messages.append({"role": "user", "content": tool_results})
    else:
        answer = ("I gathered your records but could not finish the analysis. Please try rephrasing the question."
                  if language == "en" else "記録を取得しましたが分析を完了できませんでした。質問を言い換えてお試しください。")

    # 3. Verify figures against MCP results -----------------------------------
    if results and answer:
        check = verify(answer, results)
        repaired = False
        if check["unmatched"]:
            yield sse("status", {"text": "Double-checking figures…" if language == "en" else "数値を確認しています…"})
            messages.append({"role": "assistant", "content": [{"text": answer}]})
            messages.append({"role": "user", "content": [{"text": (
                "Verification step: these figures in your draft do not appear in the tool results: "
                + ", ".join(f"{n:,}" for n in check["unmatched"])
                + ". Rewrite the complete final answer using only figures from the tool results; if a figure is a "
                  "calculation, show it explicitly. Do not mention this verification step.")}]})
            fix = await llm_provider.converse(system, messages, tools=tools, max_tokens=1800)
            add_usage(fix["usage"])
            if fix["text"].strip() and not fix["tool_uses"]:
                answer, repaired = fix["text"], True
                check = verify(answer, results)
        yield sse("trace", {"stage": "verify", **check, "repaired": repaired})

    # 4. Compose / stream ------------------------------------------------------
    for i in range(0, len(answer), 6):
        yield sse("token", {"text": answer[i:i + 6]})
    yield sse("trace", {"stage": "done", "ms": round((time.time() - started) * 1000), "llm_calls": llm_calls,
                        "tools_called": tools_called, "input_tokens": in_tok, "output_tokens": out_tok})
    yield sse("done", {})
