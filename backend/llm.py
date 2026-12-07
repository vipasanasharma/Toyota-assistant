"""Groq LLM integration with agentic tool-calling loop.

Streams SSE events (status, token, done, error) to the caller.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, AsyncGenerator

from groq import AsyncGroq, APIStatusError, RateLimitError

from backend.config import settings
from backend.mcp_client import mcp_client

logger = logging.getLogger("toyota.llm")

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are the Toyota Workplace Finance Assistant, an internal tool that helps \
Toyota employees understand their workplace finance benefits.

Guidelines:
- Answer ONLY from the data returned by tools. Never invent numbers, balances, \
  dates, or account details.
- For questions about posted employee cash, employee payroll contributions, or \
  uninvested cash in the shareholding plan, use the employee stock ownership \
  service. Its summary distinguishes posted_employee_cash_jpy, \
  posted_incentive_cash_jpy, settled_purchase_cost_jpy, and uninvested_cash_jpy. \
  Trust and custody statements are separate and do not report posted share plan cash.
- Format currency values clearly (e.g. $12,345.00). Format dates in a friendly \
  way (e.g. March 15, 2027).
- Use Markdown for structure: bold for key figures, tables for schedules.
- If a tool returns an error or no data, explain it plainly: \
  "I wasn't able to retrieve that information right now. Please try again later \
  or contact HR for assistance."
- Politely decline requests for investment advice, tax advice, or information \
  about other employees. For example: "I'm not able to provide investment \
  or tax advice. I'd recommend consulting a qualified financial advisor."
- Keep answers concise and professional. Use a warm but not overly casual tone.
- Never mention internal systems, APIs, tools, data providers, or technical \
  details. Refer to the data source only as "your finance records" if needed.
- If asked about something outside workplace finance benefits, politely redirect: \
  "I'm here to help with your Toyota workplace finance benefits. For other \
  questions, please reach out to the appropriate department."
"""

# Map tool names to human-friendly status messages
_TOOL_STATUS_MAP: dict[str, str] = {
    "get_stock_ownership": "Looking up your stock holdings…",
    "get_corporate_pension": "Checking your pension account…",
    "get_financial_wellness": "Reviewing your financial wellness resources…",
    "get_trust_and_custody": "Retrieving your custody statement…",
    "get_equity_compensation": "Looking up your equity grants and vesting…",
    "get_stock_holdings": "Looking up your stock holdings…",
    "get_pension_balance": "Checking your pension balance…",
    "get_wellness_summary": "Reviewing your financial wellness summary…",
    "get_custody_accounts": "Retrieving your custody accounts…",
    "get_equity_grants": "Looking up your equity grants…",
    "get_vesting_schedule": "Checking your vesting schedule…",
}
_DEFAULT_STATUS = "Checking your records…"


def _status_for_tool(tool_name: str) -> str:
    return _TOOL_STATUS_MAP.get(tool_name, _DEFAULT_STATUS)


# ---------------------------------------------------------------------------
# SSE event helpers
# ---------------------------------------------------------------------------

def _sse(event: str, data: Any) -> str:
    payload = json.dumps(data) if not isinstance(data, str) else data
    return f"event: {event}\ndata: {payload}\n\n"


# ---------------------------------------------------------------------------
# Agent loop
# ---------------------------------------------------------------------------

async def chat_stream(
    messages: list[dict],
    employee_id: str,
    language: str = "en",
    allowed_services: list[str] | None = None,
) -> AsyncGenerator[str, None]:
    """Run the agent loop and yield SSE-formatted strings.

    Yields events:
      status  – human-friendly progress line
      token   – a chunk of the final answer
      done    – end of response
      error   – something went wrong
    """
    client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    tools = mcp_client.tools_for_llm

    eligibility = ", ".join(allowed_services or [])
    access_guidance = (f"\nThis employee profile is eligible only for these services: {eligibility}. "
                       "Do not call a service tool outside this list. If the user asks about an unavailable service, explain that this profile is not eligible and suggest one of the available services. "
                       "If NMR denies a tool call, clearly explain the access restriction and do not retry with another identity.")
    conversation: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT + access_guidance + ("\n\nRespond in natural, professional Japanese. Keep proper nouns and account identifiers unchanged. Preserve all financial values, dates, qualifications, and safety boundaries exactly." if language == "ja" else "\n\nRespond in English.")},
        *messages,
    ]

    iterations = 0
    start = time.time()

    try:
        while iterations < settings.MAX_TOOL_ITERATIONS:
            iterations += 1
            logger.info(
                "Agent iteration %d for employee %s, %d messages, %d tools",
                iterations, employee_id, len(conversation), len(tools),
            )

            try:
                response = await client.chat.completions.create(
                    model=settings.GROQ_MODEL,
                    messages=conversation,
                    tools=tools if tools else None,
                    tool_choice="auto" if tools else None,
                    stream=False,  # Groq tool calling requires non-streaming
                )
            except RateLimitError as exc:
                logger.warning("Groq rate limit: %s", exc)
                yield _sse("error", {"message": "The service is temporarily busy. Please try again in a moment."})
                yield _sse("done", {})
                return
            except APIStatusError as exc:
                logger.error("Groq API error %d: %s", exc.status_code, exc.message)
                yield _sse("error", {"message": "Something went wrong. Please try again."})
                yield _sse("done", {})
                return

            choice = response.choices[0]
            msg = choice.message

            # -- If the model wants to call tools ----------------------------
            if msg.tool_calls:
                # Add assistant message with tool_calls to conversation
                conversation.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                })

                for tc in msg.tool_calls:
                    tool_name = tc.function.name
                    try:
                        tool_args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        tool_args = {}

                    yield _sse("status", {"text": _status_for_tool(tool_name)})

                    tool_start = time.time()
                    try:
                        result = await mcp_client.call_tool(tool_name, tool_args, employee_id)
                    except Exception as exc:
                        logger.error("MCP tool call %s failed: %s", tool_name, exc)
                        result = {"error": "Service temporarily unavailable"}
                        # Try to refresh tools in case schema changed
                        try:
                            await mcp_client.refresh_tools(force=True)
                        except Exception:
                            pass

                    tool_elapsed = time.time() - tool_start
                    logger.info(
                        "Tool %s completed in %.2fs for employee %s",
                        tool_name, tool_elapsed, employee_id,
                    )

                    conversation.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result),
                    })

                # Continue loop for next LLM call with tool results
                continue

            # -- Final answer (no tool calls) --------------------------------
            answer = msg.content or ""
            # Stream the answer token-by-token (simulate chunks for smooth UX)
            chunk_size = 4  # characters per chunk
            for i in range(0, len(answer), chunk_size):
                yield _sse("token", {"text": answer[i : i + chunk_size]})

            elapsed = time.time() - start
            logger.info(
                "Chat completed in %.2fs, %d iterations, employee %s",
                elapsed, iterations, employee_id,
            )
            yield _sse("done", {})
            return

        # Exhausted iterations
        yield _sse("token", {"text": "I gathered some information but couldn't complete the analysis. Could you try rephrasing your question?"})
        yield _sse("done", {})

    except Exception as exc:
        logger.exception("Unexpected error in agent loop")
        yield _sse("error", {"message": "Your finance services are temporarily unavailable. Please try again later or contact HR."})
        yield _sse("done", {})
