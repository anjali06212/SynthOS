# SynthOS — RAID Log (Risks, Assumptions, Issues, Dependencies)

## Risks
| ID | Category | Risk Description | Likelihood | Impact | Severity | Mitigation | Owner |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 | Security | LLM-generated SQL executes destructive or multi-statement queries | Medium | Critical | **High** | Enforce `SELECT`/`WITH`-only regex, block DDL/DML/comments/semicolons, cap `LIMIT 100`, open SQLite with `?mode=ro` | Backend |
| R-02 | Quality | Hallucinated numbers or invalid `[n]` citations erode user trust | High | High | **High** | Deterministic claim verification in `validation_node.py` + verified citation highlighting in UI | AI Platform |
| R-03 | Cost | Heavy usage hits Gemini free-tier quota or spikes token spend | Medium | Medium | **Medium** | Daily per-user quota (`daily_token_limit=80000`), graceful error when `MISTRAL_API_KEY` is unset | Platform Ops |
| R-04 | Reliability | Optional Supabase migrations (`message_feedback`, `query_metrics`) missing in an environment | Medium | Medium | **Medium** | Best-effort writes & graceful `try/except` defaults in `/admin/usage/observability` | Backend |
| R-05 | Tech Debt | Windows DLL collision if `google-genai` loads before `torch` | Low | High | **Medium** | Preserve strict import ordering in `backend/main.py` guarded by `test_main_import_order.py` | Backend |

## Assumptions
- **A-01:** Local users run with `GEMINI_API_KEY` configured and `FORCE_MISTRAL=false` (optional Mistral/Tavily/Exa/Jina keys unset).
- **A-02:** `backend/.env` and `frontend/.env` are maintained locally and excluded from Git via `.gitignore`.
- **A-03:** Apache-2.0 attribution (`Copyright 2026 Mohammed Aziz Hammemi`) remains intact in root `LICENSE` and `README.md`.

## Issues & Decisions
- **I-01 (Resolved):** `ThemeContext` previously defaulted to `system`; updated to default to `dark` per SynthOS brand spec.
- **I-02 (Resolved):** Added `remark-gfm` to `ChatMessageBubble.tsx` so Markdown tables returned from SQL queries render properly.

## Dependencies
- **D-01:** FastAPI + LangGraph + ChromaDB + SQLite (`pandas`/`openpyxl` for `.xlsx`).
- **D-02:** Supabase PostgreSQL for users, projects, collections, chats, notes, usage, feedback, and query metrics.
- **D-03:** React 19 + Vite + Tailwind CSS v4 + Recharts for the frontend workspace and admin observability UI.
