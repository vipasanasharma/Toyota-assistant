# Toyota Workplace Finance Assistant

An AI assistant that lets Toyota **employees** ask about their own workplace-finance benefits and lets **HR** explore plan-level statistics. All data comes live from the provider **NMR** through its MCP server ([NMR-Finance](https://github.com/vipasanasharma/NMR-Finance)).

It runs on **AWS Bedrock Claude Haiku** with an **agentic MCP harness**:

```
Question ─▶ Router (LLM picks the minimal NMR tool set + plan; keyword fallback)
         ─▶ Executor (only the selected tools, parallel MCP calls, identity injected server-side)
         ─▶ Verifier (every ¥ figure traced back to MCP results; one repair pass)
         ─▶ Composer (English / 日本語, ¥ formatting)
```

Each stage streams to an **Agent trace** panel in the UI: the tools selected, each MCP call's latency and NMR request ID, NMR denials such as `SERVICE_ACCESS_DISABLED`, and the verification result.

## Features

- **Sign-in toggle:** Employee | HR admin, using demo profiles with no password.
- **Employee home:** a live "my benefits" snapshot. It makes parallel MCP calls without the LLM and covers shareholding, Workplace NISA (with NISA account ID), corporate DC, equity vesting and Zaikei.
- **HR home:** live plan cards and eligibility by plan. HR answers are aggregate-only, and requests about a named individual are declined.
- **Full Japanese mode:** UI, suggestions and answers.
- **Provider enforcement:** NMR, not the chatbot, makes every access decision (switches, eligibility, privacy).

## Quick start

Requires Python 3.11+ and a running NMR provider (start NMR-Finance first; it serves MCP at `:8000/mcp`).

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip ...
cp .env.example .env
# Edit .env:
#   NMR_JWT_SECRET = same value as NMR-Finance/backend/.env
#   AWSACCESS_KEY_ID / AWSSECRET_KEY / AWS_REGION / AWS_MODEL for Bedrock
.venv/bin/python -m uvicorn backend.main:app --port 8002
```

Open **http://127.0.0.1:8002**. To work without NMR, set `USE_MOCK_MCP=true` and `NMR_MCP_URL=http://127.0.0.1:9000/mcp` to use the built-in synthetic mock.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `NMR_MCP_URL` | `http://127.0.0.1:8000/mcp` | NMR MCP endpoint |
| `NMR_TENANT_ID` | `toyota-demo` | Tenant claim in signed tokens |
| `NMR_JWT_SECRET` | *(required)* | Shared with NMR; signs short-lived employee and HR tokens |
| `NMR_EMPLOYEE_E100x` | `EMP-00x` | Toyota → NMR participant mapping |
| `NMR_HR_PRINCIPAL` | `corporate:toyota-hr` | HR identity for `hr_*` tools |
| `AWSACCESS_KEY_ID`, `AWSSECRET_KEY` | *(required)* | Bedrock credentials (standard `AWS_ACCESS_KEY_ID` names also work) |
| `AWS_REGION`, `AWS_MODEL` | `ap-south-1`, `global.anthropic.claude-haiku-5-5` | Bedrock region and model |
| `USE_MOCK_MCP` | `false` | Start the synthetic mock MCP server on :9000 |
| `SESSION_SECRET` | *(default)* | Session signing secret |
| `MAX_TOOL_ITERATIONS` | `6` | Harness tool-loop limit |

## Demo profiles

| Profile | NMR record | Enrolled services |
| --- | --- | --- |
| Aiko Mori · Engineering | EMP-001 | Shareholding, DC, equity, custody, wellness, NISA, Zaikei |
| Kenji Sato · Manufacturing | EMP-002 | Shareholding, DC, equity, custody, wellness, NISA, Zaikei |
| Yui Tanaka · Finance | EMP-003 | DC, equity, wellness, NISA (no shareholding, which demonstrates a provider denial) |
| Toyota HR · Benefits Admin | `corporate:toyota-hr` | Aggregate plan statistics only |

## Demo script

1. **Aiko:** "How many shares do I hold, and how much NISA quota is left?" The trace shows Shareholding + NISA tools, parallel MCP calls, and the verifier passing.
2. **Yui:** "How many shares do I own?" NMR returns `INSUFFICIENT_PERMISSIONS`.
3. In the NMR portal, turn **Workplace NISA** off and ask again. NISA is blocked while shares still answer. Turn it back on.
4. **HR:** "How many RSUs and options vest in the next 6 months, by month?" Then ask "Show me Aiko Mori's NISA balance", which is declined.
5. Switch to **日本語** and ask the same questions.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/employees` | Employee and HR demo profiles |
| `POST` | `/api/login` / `/api/logout` | Start or end a session |
| `GET` | `/api/me` | Current profile (with persona) |
| `GET` | `/api/me/overview` | Employee benefit snapshot (direct MCP calls) |
| `GET` | `/api/hr/overview` | HR plan overview (direct MCP call) |
| `GET` | `/api/mcp-catalog` | Tools the harness may use for this persona |
| `GET` | `/api/suggestions` | Persona-specific starter questions (en / ja) |
| `POST` | `/api/chat` | Chat via SSE (`status`, `trace`, `token`, `error`, `done`) |
| `POST` | `/api/new-conversation` | Clear history |
| `GET` | `/api/health` | MCP reachability, tool count, model |

## Project structure

```
backend/
  main.py          FastAPI app, routes, personas, overview endpoints
  harness.py       Agentic MCP harness (router, executor, verifier, composer)
  llm_provider.py  AWS Bedrock Converse client with tool use
  mcp_client.py    MCP client: discovery, tool metadata, employee/HR token signing
  sessions.py      Demo profiles and in-memory sessions
  config.py        Environment configuration
  llm.py           Compatibility shim (re-exports harness.run)
mock_nmr_mcp/      Synthetic stand-alone mock MCP server
frontend/          index.html, styles.css, app.js, language.js (EN/JA)
```

## Security notes

- The browser talks only to this backend. It never sees AWS keys, MCP URLs, tokens or raw tool output.
- Identity and auth parameters are stripped from tool schemas shown to the LLM and injected server-side.
- Employee tokens are read-only (`read:finance`). HR tokens are `corporate_admin` with `plan:read`. Both expire after 10 minutes.
- NMR enforces switches, eligibility and aggregate-only privacy on every call.

Demo only, with synthetic data. Not financial advice.
