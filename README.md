# SynthOS
 
**A standalone AI research and analytics workspace: ask questions about your documents and datasets, and get answers with verified citations.**
<img width="1608" height="797" alt="image" src="https://github.com/user-attachments/assets/7e1f0bde-d68e-41a7-8c04-26c981d7e482" />

SynthOS combines hybrid document RAG, read-only Text-to-SQL over CSV/Excel files, a "Blind Spot" radar that tells you what a document is missing, deterministic claim and citation verification, an automated evaluation suite, and an admin observability dashboard.
 
> SynthOS is derived from and extends [OmniResearch](#license--attribution) (Apache-2.0). See [License & Attribution](#license--attribution).
 
---
 
## Table of Contents
 
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [Evaluation & Testing](#evaluation--testing)
- [Project Governance & Delivery](#project-governance--delivery)
- [Development History (Jira)](#development-history-jira)
- [Known Limitations](#known-limitations)
- [License & Attribution](#license--attribution)
 
---
 
## Key Features
 
### Research and answers
| Feature | What it does |
|---|---|
| **Hybrid Document RAG** | FastAPI + LangGraph + ChromaDB with BM25 lexical search, Reciprocal Rank Fusion and a cross-encoder reranker (`BAAI/bge-reranker-base`). Embeddings use `gemini-embedding-001` at 768 dimensions. |
| **Hybrid Text-to-SQL** | Upload `.csv` and `.xlsx` files next to PDFs and URLs. Numerical and aggregation questions are routed to a strictly validated, read-only `SELECT` engine on SQLite (`?mode=ro`, 100-row cap), and results are shown as tables in chat. Code: `backend/services/sql_store.py`, `backend/graph/nodes/sql_node.py`. |
| **Claim & Citation Verification** | Before an answer is returned, numerical claims and inline `[n]` citations are checked against the retrieved source chunks. Verified citations are highlighted in green (`#4ADE80`) and link to the PDF preview. Code: `backend/graph/nodes/validation_node.py`. |
| **Zero-Prompt "Blind Spot" Radar** (`KAN-12`) | Right after a file is uploaded with the `+` button, Gemini Flash reads the parsed document and shows **3 concrete missing insights** (such as missing metrics, undefined terms or unaddressed risks) in a dismissible card with one-click follow-up prompts. |
 
### Workspace experience
- Direct `+` file uploads in chat.
- Resizable **Sources** drawer, with downloads from local disk (`uploaded_files/`) and a Supabase Storage fallback.
- **Stop generation** button (`AbortController`) and a typing animation.
- Global caching and prefetching with **TanStack Query**.
- Dark-first design system (matte black `#0A0A0A`, charcoal `#141414` / `#1F1F1F`, light green `#4ADE80`) with a Light Mode toggle. Fonts: Space Grotesk (headings), Inter (body), JetBrains Mono (metrics and code).
 
### Quality and observability
- **Automated RAG evaluation suite** (`backend/evals/`): a 28-case golden benchmark covering single-chunk, multi-hop and unanswerable questions. Latest run: **28/28 passed** (recall 1.0, citations 1.0, faithfulness 0.90). View and re-run it from **Admin → Evaluations**.
- **User feedback loop**: thumbs up/down on assistant messages.
- **Admin → Usage dashboard**: P95 latency, negative-feedback rate, average tokens per query, and a 4-stage **user activation funnel** (Signup → Collection Upload → First Query → Note Created).
 
---
 
## Architecture
 
```
Upload (PDF / URL / CSV / XLSX)
        │
        ├── Documents ──► parse ──► chunk ──► embeddings (gemini-embedding-001, 768d) ──► ChromaDB
        │                                     └──► BM25 index
        │                                     └──► Blind Spot Radar (Gemini Flash)
        └── Tables ─────► SQLite (read-only)
 
Question ──► LangGraph router
              ├── Document question ──► hybrid retrieval (vector + BM25 + RRF) ──► cross-encoder rerank ──► answer
              └── Numerical question ─► validated read-only SELECT (100-row cap) ──► table
 
Answer ──► claim & citation verification ──► response with verified [n] citations
```
 
**Storage:** durable local disk (`uploaded_files/`) with Supabase Storage as a fallback for downloads. Supabase (Auth and PostgreSQL) also holds application data.
 
---
 
## Tech Stack
 
| Layer | Technologies |
|---|---|
| **Backend** | FastAPI, LangGraph, Supabase (Auth / PostgreSQL), ChromaDB, BM25, SQLite (read-only Text-to-SQL), Gemini (`google-genai`, `gemini-embedding-001`) |
| **Retrieval** | Reciprocal Rank Fusion, `BAAI/bge-reranker-base` cross-encoder |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, Recharts, `react-markdown` + `remark-gfm`, `react-pdf` |
 
---
 
## Getting Started
 
### Prerequisites
- Python 3.11+ (tested on 3.12)
- Node.js 20+ and npm
- A `GEMINI_API_KEY`. The app works with `FORCE_MISTRAL=false` and the optional Mistral, Tavily, Exa and Jina keys left unset.
 
### 1. Backend
```bash
cd backend
pip install -r requirements.txt
 
# Install PyTorch separately (CPU or CUDA), for example CPU:
pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
 
uvicorn main:app --reload
```
 
**Database setup:** apply the latest schema in `backend/supabase_schema.sql` using the Supabase SQL Editor. It creates the `message_feedback`, `query_metrics` and `sql_tables_meta` tables.
 
To save Blind Spot Radar results in Supabase, also run:
```sql
ALTER TABLE public.collection_items ADD COLUMN IF NOT EXISTS blind_spots JSONB;
```
 
### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open the local Vite URL (http://localhost:5173).
 
---
 
## Evaluation & Testing
 
```bash
# Offline RAG evaluation suite
cd backend
python -m evals.run_evals
 
# Backend tests
pytest
 
# Frontend typecheck, tests and build
cd ../frontend
npm run typecheck
npm test
npm run build
```
 
The release gates and metric definitions are in [`docs/product/EVAL_FRAMEWORK.md`](docs/product/EVAL_FRAMEWORK.md).
 
---
 
## Project Governance & Delivery
 
| Document | Purpose |
|---|---|
| [`docs/product/PRD.md`](docs/product/PRD.md) | Product Requirements Document |
| [`docs/product/EVAL_FRAMEWORK.md`](docs/product/EVAL_FRAMEWORK.md) | Evaluation framework and release gates |
| [`docs/pmo/ROADMAP.md`](docs/pmo/ROADMAP.md) | Phased roadmap and Jira mapping |
| [`docs/pmo/RAID_LOG.md`](docs/pmo/RAID_LOG.md) | Risks, assumptions, issues and dependencies |
| [`jira_backlog.csv`](jira_backlog.csv) | Jira backlog export |
| [`SECURITY.md`](SECURITY.md) | Security policy |
 
---
 
## Development History (Jira)
 
Development was tracked in Jira (KAN-1 to KAN-12). A CSV export is included in [`jira_backlog.csv`](jira_backlog.csv). Board: SynthOS on Jira (requires an Atlassian login).
 
| Key | Type | Summary | Status |
|---|---|---|---|
| KAN-1 | Task | Update landing footer author and remove GitHub button | Done |
| KAN-2 | Task | Replace contact email with anjalids989@gmail.com | Done |
| KAN-3 | Story | Auto-approve new users on signup and remove placeholder seed | Done |
| KAN-4 | Story | Replace agent status text with typing animation | Done |
| KAN-5 | Story | Faster AI replies and router/reranker fast path | Done |
| KAN-6 | Story | Backend connection reuse and fast path | Done |
| KAN-7 | Story | Add stop generation button to chat input | Done |
| KAN-8 | Story | Use Gemini API embeddings (`gemini-embedding-001`) instead of Ollama | Done |
| KAN-9 | Story | Simplify chat uploads with + button and resizable Sources panel | Done |
| KAN-10 | Task | Login logs fix and 100% RAG evaluation suite pass | Done |
| KAN-11 | Story | Global frontend caching, prefetching and optimistic UI | Done |
| KAN-12 | Story | Add Zero-Prompt Blind Spot Radar on file upload | Done |
 
---
 
## Known Limitations
 
- The evaluation suite has **28 cases**, which is a small benchmark. A 28/28 pass shows the core flows work, not that accuracy is high on every kind of document.
- Faithfulness scored **0.90**, so some answers can still contain statements the sources don't fully support. Always check the highlighted citations.
- Text-to-SQL is read-only and capped at 100 rows per query.
- Document and table answers depend on the quality of file parsing (for example, scanned PDFs).
 
---
 
## License & Attribution
 
SynthOS is licensed under the **Apache License 2.0** (see [`LICENSE`](LICENSE)).
 
SynthOS is derived from and extends **OmniResearch** (Apache-2.0, Copyright 2026 Mohammed Aziz Hammemi). All original copyright notices in `LICENSE` are preserved.
 
---
 
**Author:** Anjali D S · anjalids989@gmail.com · [GitHub](https://github.com/anjali06212/) · [LinkedIn](https://www.linkedin.com/in/anjali-d-s-504209323/)
 
