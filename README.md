# Weidianbao — AI Agent Starter

A small, extensible AI Agent service built with Python, FastAPI, and the OpenAI Responses API.

## Features

- HTTP chat endpoint: `POST /api/chat`
- Health check: `GET /health`
- OpenAI API key loaded from environment variables
- No secrets committed to the repository
- Basic automated tests

## Quick start

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and set `OPENAI_API_KEY`.

4. Start the API:

   ```bash
   uvicorn app.main:app --reload
   ```

5. Open the interactive API docs at http://127.0.0.1:8000/docs.

## Chat example

```bash
curl -X POST http://127.0.0.1:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"你好，请介绍一下你自己。"}'
```

## Project layout

```text
app/
  __init__.py
  main.py
  agent.py
tests/
  test_health.py
.env.example
.gitignore
requirements.txt
```

## Security

- Put API keys only in your local `.env` file or your deployment secret manager.
- Never commit `.env`, API keys, access tokens, or passwords.
- Rotate a key immediately if it is accidentally exposed.

## Next steps

Add conversation persistence, tool calling, authentication, and a web UI only when the basic API is running reliably.
