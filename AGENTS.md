# Repository instructions

## Project
- This repository is a Python AI Agent starter built with FastAPI and the OpenAI Python SDK.
- Keep the application small, readable, and easy to run locally.
- Main application code lives in `app/`; automated tests live in `tests/`.

## Development
- Use Python 3.11 or newer.
- Install dependencies with `python -m pip install -r requirements.txt`.
- Run tests with `python -m pytest -q`.
- Run the API locally with `uvicorn app.main:app --reload`.
- Keep API routes and request/response models in `app/main.py`; keep model-provider interaction in `app/agent.py`.

## Configuration and security
- Read provider configuration from environment variables: `AI_API_KEY`, `AI_BASE_URL`, and `AI_MODEL`.
- Use `.env.example` to document required configuration; never commit real credentials, tokens, or secrets.
- Do not log API keys, authorization headers, or sensitive user content.
- Validate external input and return safe, useful errors without exposing stack traces or secrets.
- Do not change the configured provider or model defaults without a clear reason and corresponding documentation/tests.

## Change requirements
- Add or update tests for behavior changes and bug fixes.
- Preserve the existing API contract unless the task explicitly requests a breaking change.
- Keep dependencies minimal and update `requirements.txt` when dependencies change.
- Before finishing, run `python -m pytest -q` and report the result. If tests cannot run, explain why.
