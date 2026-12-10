"""Compatibility shim: the chat loop now lives in backend.harness (agentic MCP harness on AWS Bedrock)."""

from backend.harness import run as chat_stream  # noqa: F401
