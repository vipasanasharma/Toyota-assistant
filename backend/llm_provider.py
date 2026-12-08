"""AWS Bedrock (Claude Haiku) client using the Converse API with tool use."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import boto3
from botocore.config import Config

from backend.config import settings

logger = logging.getLogger("toyota.llm_provider")

_client = None


def _bedrock():
    global _client
    if _client is None:
        kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION,
                                  "config": Config(read_timeout=60, retries={"max_attempts": 3, "mode": "adaptive"})}
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
            kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY
        _client = boto3.client("bedrock-runtime", **kwargs)
    return _client


def configured() -> bool:
    return bool(settings.AWS_MODEL and settings.AWS_REGION)


def to_bedrock_tools(openai_tools: list[dict]) -> list[dict]:
    """Convert OpenAI-style function schemas (from mcp_client) to Converse toolSpecs."""
    specs = []
    for tool in openai_tools:
        fn = tool["function"]
        specs.append({"toolSpec": {"name": fn["name"], "description": fn.get("description") or fn["name"],
                                   "inputSchema": {"json": fn.get("parameters") or {"type": "object", "properties": {}}}}})
    return specs


def history_to_messages(history: list[dict]) -> list[dict]:
    """Convert simple {role, content:str} history into Converse messages (alternating, user first)."""
    messages: list[dict] = []
    for item in history:
        role = "assistant" if item.get("role") == "assistant" else "user"
        text = (item.get("content") or "").strip()
        if not text:
            continue
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"].append({"text": text})
        else:
            messages.append({"role": role, "content": [{"text": text}]})
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    return messages


async def converse(system: str, messages: list[dict], tools: list[dict] | None = None,
                   max_tokens: int = 1500, **_ignored) -> dict:
    """Run one Converse call. Returns {text, tool_uses, message, usage, stop_reason}."""
    request: dict[str, Any] = {
        "modelId": settings.AWS_MODEL,
        "system": [{"text": system}],
        "messages": messages,
        "inferenceConfig": {"maxTokens": max_tokens},  # this model rejects `temperature`
    }
    if tools:
        request["toolConfig"] = {"tools": tools, "toolChoice": {"auto": {}}}
    response = await asyncio.to_thread(_bedrock().converse, **request)
    message = response["output"]["message"]
    text = "".join(block.get("text", "") for block in message.get("content", []) if "text" in block)
    tool_uses = [block["toolUse"] for block in message.get("content", []) if "toolUse" in block]
    return {"text": text, "tool_uses": tool_uses, "message": message,
            "usage": response.get("usage", {}), "stop_reason": response.get("stopReason")}
