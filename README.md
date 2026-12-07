# Toyota Workplace Finance Assistant

An employee-facing chatbot that lets Toyota employees ask natural-language questions about their workplace finance benefits — stock ownership, corporate pension, financial wellness, trust & custody, and equity compensation.

The data comes from the **NMR Workplace Finance Platform** (an external MCP server). The assistant uses **Groq** (Llama 3.3 70B) as the LLM with tool calling, so it can dynamically query the finance platform and return accurate, formatted answers.

---

## Quick start

Requires **Python 3.11+**.

```bash
# 1. Clone and enter the project
cd toyota-assistant

# 2. Create a virtual environment (use python3.11 / py -3.11 if your default python is older)
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
cp .env.example .env
# Edit .env and add your GROQ_API_KEY

# 5. Configure the NMR connection (see below), then run the assistant
uvicorn backend.main:app --reload --port 8001
```

Open **http://localhost:8000** in your browser. Pick a demo employee and start chatting.

---

## Connect your MCP server

The NMR provider API hosts the MCP endpoint at `http://127.0.0.1:8000/mcp`.
Start NMR first using the instructions in the NMR repository. Then configure this
app's `.env`:

```dotenv
NMR_MCP_URL=http://127.0.0.1:8000/mcp
NMR_TENANT_ID=toyota-demo
NMR_JWT_SECRET=<same value as NMR/backend/.env>
USE_MOCK_MCP=false
```

The Toyota adapter signs a short lived, read-only employee token and sends it
through MCP. NMR validates it and applies the tenant master switch, service
switch, employee eligibility, and audit policy on every tool call. The local
demo mapping covers E1001-E1003 to NMR's EMP-001-EMP-003 records; provision or
map any additional Toyota demo employees to NMR employee records before using
them. Keep the shared signing secret server-side in both apps.

That's it. The assistant discovers tools dynamically — if the MCP server exposes new or renamed tools, they will be picked up automatically without any code changes.

---

## Configuration reference

All configuration is via the `.env` file:

| Variable | Default | Description |
|---|---|---|
| `NMR_MCP_URL` | `http://127.0.0.1:8000/mcp` | Streamable HTTP endpoint hosted by NMR |
| `NMR_MCP_TOKEN` | *(empty)* | Optional static MCP bearer token |
| `NMR_TENANT_ID` | `toyota-demo` | NMR tenant used in employee JWTs |
| `NMR_JWT_SECRET` | *(required for live NMR)* | Must match NMR's backend signing secret |
| `GROQ_API_KEY` | *(required)* | API key from [console.groq.com](https://console.groq.com) |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model to use for chat |
| `USE_MOCK_MCP` | `true` | Start the built-in mock MCP server for local dev |
| `SESSION_SECRET` | *(default)* | Secret for signing session cookies |

---

## Architecture

```
Browser UI  →  Toyota backend (FastAPI, :8001)  →  Groq LLM + NMR MCP (:8000/mcp)
```

- The browser only talks to the Toyota backend (`/api/*`). It never contacts Groq or MCP directly.
- The backend acts as an MCP client and calls the Groq API for the LLM.
- No API keys, MCP URLs, tool names, or raw tool output are ever sent to the browser.
- Employee identity is managed server-side — the LLM cannot choose whose data to fetch.

---

## Project structure

```
toyota-assistant/
  backend/
    main.py            # FastAPI app, routes, static serving
    mcp_client.py      # MCP connection, tool discovery, schema conversion
    llm.py             # Groq client + agent loop
    sessions.py        # Demo employees + session handling
    config.py          # Environment configuration
  mock_nmr_mcp/
    server.py          # Built-in mock MCP server with synthetic data
  frontend/
    index.html         # Single-page app
    styles.css         # Responsive styles with dark mode
    app.js             # Client-side logic
  .env.example
  requirements.txt
  README.md
```

---

## API endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/login` | Log in as a demo employee |
| `POST` | `/api/logout` | Log out |
| `GET` | `/api/me` | Get current employee info |
| `GET` | `/api/health` | Health check (MCP reachable, tools count) |
| `GET` | `/api/suggestions` | Starter questions |
| `GET` | `/api/employees` | List demo employees |
| `POST` | `/api/chat` | Chat (SSE stream) |
| `POST` | `/api/new-conversation` | Clear conversation history |

---

## Demo employees

| ID | Name | Role |
|---|---|---|
| E1001 → EMP-001 | Aiko Mori | Engineering |
| E1002 → EMP-002 | Kenji Sato | Manufacturing |
| E1003 → EMP-003 | Yui Tanaka | Finance |

---

## Security notes

- Employee identity is injected server-side. The LLM never sees or controls the `employee_id` parameter.
- API keys and MCP tokens are never sent to the browser.
- Tool names and raw JSON responses are never exposed in the UI.
- The system prompt instructs the LLM to refuse requests about other employees.

---

## License

Internal use only. © Toyota Motor Corporation.
