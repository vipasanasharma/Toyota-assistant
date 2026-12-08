"""Application configuration loaded from environment / .env file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)


class Settings:
    """Simple settings container – reads from env once at import time."""

    NMR_MCP_URL: str = os.getenv("NMR_MCP_URL", "http://127.0.0.1:8000/mcp")
    NMR_MCP_TOKEN: str = os.getenv("NMR_MCP_TOKEN", "")
    NMR_TENANT_ID: str = os.getenv("NMR_TENANT_ID", "toyota-demo")
    NMR_JWT_SECRET: str = os.getenv("NMR_JWT_SECRET", "")
    NMR_API_EMPLOYEE_MAP: dict[str, str] = {
        "E1001": os.getenv("NMR_EMPLOYEE_E1001", "EMP-001"),
        "E1002": os.getenv("NMR_EMPLOYEE_E1002", "EMP-002"),
        "E1003": os.getenv("NMR_EMPLOYEE_E1003", "EMP-003"),
    }

    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

    # AWS Bedrock (Claude Haiku) – variable names as provided in .env
    AWS_ACCESS_KEY_ID: str = (os.getenv("AWSACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY_ID") or "").strip()
    AWS_SECRET_ACCESS_KEY: str = (os.getenv("AWSSECRET_KEY") or os.getenv("AWS_SECRET_ACCESS_KEY") or "").strip()
    AWS_REGION: str = (os.getenv("AWS_REGION") or "ap-south-1").strip()
    AWS_MODEL: str = (os.getenv("AWS_MODEL") or "global.anthropic.claude-haiku-5-5").strip()

    HR_PRINCIPAL: str = os.getenv("NMR_HR_PRINCIPAL", "corporate:toyota-hr")

    USE_MOCK_MCP: bool = os.getenv("USE_MOCK_MCP", "false").lower() in ("true", "1", "yes")

    SESSION_SECRET: str = os.getenv("SESSION_SECRET", "toyota-demo-secret-change-me")

    # Agent loop
    MAX_TOOL_ITERATIONS: int = int(os.getenv("MAX_TOOL_ITERATIONS", "6"))
    MCP_CALL_TIMEOUT: int = int(os.getenv("MCP_CALL_TIMEOUT", "15"))  # seconds
    MCP_REFRESH_INTERVAL: int = int(os.getenv("MCP_REFRESH_INTERVAL", "300"))  # seconds


settings = Settings()
