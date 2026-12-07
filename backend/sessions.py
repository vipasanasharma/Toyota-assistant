"""Demo employee catalogue and lightweight server-side session store."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Demo employees
# ---------------------------------------------------------------------------

@dataclass
class Employee:
    employee_id: str
    name: str
    first_name: str
    role: str
    initials: str
    allowed_services: tuple[str, ...]


DEMO_EMPLOYEES: list[Employee] = [
    Employee("E1001", "Aiko Mori", "Aiko", "Engineering", "AM",
             ("stock", "pension", "wellness", "custody", "equity")),
    Employee("E1002", "Kenji Sato", "Kenji", "Manufacturing", "KS",
             ("stock", "pension", "wellness", "custody", "equity")),
    Employee("E1003", "Yui Tanaka", "Yui", "Finance", "YT",
             ("pension", "wellness", "equity")),
]

EMPLOYEES_BY_ID: dict[str, Employee] = {e.employee_id: e for e in DEMO_EMPLOYEES}

# ---------------------------------------------------------------------------
# Session store (in-memory – fine for a demo)
# ---------------------------------------------------------------------------

@dataclass
class Session:
    session_id: str
    employee_id: str
    created_at: float = field(default_factory=time.time)
    messages: list[dict] = field(default_factory=list)  # conversation history


_sessions: dict[str, Session] = {}


def create_session(employee_id: str) -> Session:
    """Create a new session for the given employee and return it."""
    sid = secrets.token_urlsafe(32)
    session = Session(session_id=sid, employee_id=employee_id)
    _sessions[sid] = session
    return session


def get_session(session_id: str) -> Optional[Session]:
    return _sessions.get(session_id)


def delete_session(session_id: str) -> None:
    _sessions.pop(session_id, None)


def clear_conversation(session_id: str) -> None:
    """Reset the conversation history but keep the session."""
    session = _sessions.get(session_id)
    if session:
        session.messages = []
