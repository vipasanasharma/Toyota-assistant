"""MCP client layer – connects to the NMR Workplace Finance MCP server.

Responsibilities
  • Connect over Streamable HTTP with Bearer token + tenant header
  • Discover tools dynamically (refresh periodically and on failure)
  • Convert MCP tool schemas → Groq/OpenAI function-calling schemas
  • Strip employee_id/user_id from schemas and inject them server-side
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
import jwt

from backend.config import settings

logger = logging.getLogger("toyota.mcp_client")

# Parameters that must be injected server-side, never shown to the LLM
_IDENTITY_PARAMS = re.compile(r"^(employee_id|user_id|emp_id|employeeid|userid)$", re.I)


class MCPClient:
    """Async wrapper around the MCP Python SDK client."""

    def __init__(self):
        self._tools: list[dict] = []            # raw MCP tool dicts
        self._groq_tools: list[dict] = []       # Groq/OpenAI function schemas
        self._tool_names: set[str] = set()
        self._tool_identity_param: dict[str, str] = {}  # tool_name -> original identity param name
        self._tool_meta: dict[str, dict] = {}            # tool_name -> {service, audience, title, description}
        self._last_refresh: float = 0
        self._lock = asyncio.Lock()
        self._healthy = False

    # -- public properties ---------------------------------------------------

    @property
    def tools_for_llm(self) -> list[dict]:
        """Groq-ready tool schemas (identity params stripped)."""
        return self._groq_tools

    @property
    def tool_count(self) -> int:
        return len(self._tools)

    @property
    def healthy(self) -> bool:
        return self._healthy

    # -- discovery -----------------------------------------------------------

    async def refresh_tools(self, force: bool = False) -> None:
        """(Re-)discover tools from the MCP server."""
        now = time.time()
        if not force and self._tools and (now - self._last_refresh < settings.MCP_REFRESH_INTERVAL):
            return
        async with self._lock:
            # Double-check after acquiring lock
            if not force and self._tools and (time.time() - self._last_refresh < settings.MCP_REFRESH_INTERVAL):
                return
            try:
                await self._discover()
                self._healthy = True
            except Exception:
                self._healthy = False
                logger.exception("MCP tool discovery failed")
                raise

    async def _discover(self) -> None:
        headers = self._auth_headers()
        async with create_mcp_http_client(headers=headers) as http_client:
            async with streamable_http_client(settings.NMR_MCP_URL, http_client=http_client) as (r, w, _):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    result = await session.list_tools()
                    raw_tools = result.tools
                    self._tools = raw_tools
                    self._tool_names = {t.name for t in raw_tools}
                    self._tool_identity_param = {}
                    groq_tools = []
                    self._tool_meta = {}
                    for t in raw_tools:
                        meta = dict(getattr(t, "meta", None) or {})
                        self._tool_meta[t.name] = {
                            "name": t.name,
                            "title": getattr(t, "title", None) or t.name,
                            "description": t.description or "",
                            "service": meta.get("service") or t.name.split("_")[0],
                            "audience": meta.get("audience") or ("hr" if t.name.startswith("hr_") else "employee"),
                        }
                        schema, id_param = self._mcp_to_groq_schema(t)
                        groq_tools.append(schema)
                        if id_param:
                            self._tool_identity_param[t.name] = id_param
                    self._groq_tools = groq_tools
                    self._last_refresh = time.time()
                    logger.info("Discovered %d MCP tools: %s", len(raw_tools), list(self._tool_names))

    # -- tool execution ------------------------------------------------------

    def catalog(self, persona: str = "employee") -> list[dict]:
        """Tool catalogue for the harness router, filtered by persona (employee or hr)."""
        return [m for m in self._tool_meta.values() if m["audience"] == persona]

    def tools_for(self, names: list[str]) -> list[dict]:
        """LLM-ready schemas for a subset of tools (identity/auth params stripped)."""
        wanted = set(names)
        return [t for t in self._groq_tools if t["function"]["name"] in wanted]

    def meta(self, tool_name: str) -> dict:
        return self._tool_meta.get(tool_name, {"name": tool_name, "title": tool_name, "service": "other",
                                               "audience": "employee", "description": ""})

    async def call_tool(self, tool_name: str, arguments: dict[str, Any], employee_id: str,
                        persona: str = "employee") -> Any:
        """Call a tool on the MCP server, injecting the server-side identity."""
        # Inject identity into argument if the tool schema declared an identity param
        arguments = dict(arguments)
        id_param = self._tool_identity_param.get(tool_name)
        if id_param:
            arguments[id_param] = employee_id

        headers = self._auth_headers(employee_id, persona)
        if settings.NMR_JWT_SECRET:
            arguments["auth_token"] = headers["Authorization"]
        try:
            async with create_mcp_http_client(headers=headers) as http_client:
                async with streamable_http_client(settings.NMR_MCP_URL, http_client=http_client) as (r, w, _):
                    async with ClientSession(r, w) as session:
                        await session.initialize()
                        result = await asyncio.wait_for(
                            session.call_tool(tool_name, arguments),
                            timeout=settings.MCP_CALL_TIMEOUT,
                        )
                        # Extract text content
                        contents = []
                        for block in result.content:
                            if hasattr(block, "text"):
                                try:
                                    contents.append(json.loads(block.text))
                                except json.JSONDecodeError:
                                    contents.append(block.text)
                        if result.isError:
                            logger.warning("MCP tool %s returned error: %s", tool_name, contents)
                            return {"error": str(contents)}
                        return contents[0] if len(contents) == 1 else contents
        except asyncio.TimeoutError:
            logger.error("MCP call to %s timed out after %ds", tool_name, settings.MCP_CALL_TIMEOUT)
            raise
        except Exception:
            self._healthy = False
            logger.exception("MCP call to %s failed", tool_name)
            raise

    # -- schema conversion ---------------------------------------------------

    @staticmethod
    def _mcp_to_groq_schema(tool) -> tuple[dict, str | None]:
        """Convert MCP schemas to Groq schemas, hiding server-injected identity and auth."""
        input_schema = tool.inputSchema or {"type": "object", "properties": {}}
        props = dict(input_schema.get("properties", {}))
        required = list(input_schema.get("required", []))
        removed_param: str | None = None

        # Remove identity params
        for key in list(props.keys()):
            if _IDENTITY_PARAMS.match(key) or key.lower() == "auth_token":
                props.pop(key, None)
                if key in required:
                    required.remove(key)
                if _IDENTITY_PARAMS.match(key):
                    removed_param = key

        clean_schema = {
            "type": "object",
            "properties": props,
        }
        if required:
            clean_schema["required"] = required

        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": clean_schema,
            },
        }, removed_param

    # -- helpers -------------------------------------------------------------

    @staticmethod
    def _auth_headers(employee_id: str | None = None, persona: str = "employee") -> dict[str, str]:
        headers: dict[str, str] = {}
        if persona == "hr" and settings.NMR_JWT_SECRET:
            now = datetime.now(timezone.utc)
            token = jwt.encode({
                "iss": "nmr-demo", "aud": "nmr-workplace-api",
                "sub": settings.HR_PRINCIPAL, "role": "corporate_admin",
                "scopes": ["plan:read"], "tenant_id": settings.NMR_TENANT_ID,
                "iat": now, "nbf": now, "exp": now + timedelta(minutes=10),
            }, settings.NMR_JWT_SECRET, algorithm="HS256")
            headers["Authorization"] = f"Bearer {token}"
        elif employee_id and settings.NMR_JWT_SECRET:
            provider_employee_id = settings.NMR_API_EMPLOYEE_MAP.get(employee_id, employee_id)
            now = datetime.now(timezone.utc)
            token = jwt.encode({
                "iss": "nmr-demo", "aud": "nmr-workplace-api",
                "sub": f"employee:{provider_employee_id}", "role": "employee",
                "scopes": ["read:finance"], "tenant_id": settings.NMR_TENANT_ID,
                "employee_id": provider_employee_id, "iat": now, "nbf": now,
                "exp": now + timedelta(minutes=10),
            }, settings.NMR_JWT_SECRET, algorithm="HS256")
            headers["Authorization"] = f"Bearer {token}"
        elif settings.NMR_MCP_TOKEN:
            headers["Authorization"] = f"Bearer {settings.NMR_MCP_TOKEN}"
        if settings.NMR_TENANT_ID:
            headers["X-Tenant-Id"] = settings.NMR_TENANT_ID
        return headers


# Singleton
mcp_client = MCPClient()
