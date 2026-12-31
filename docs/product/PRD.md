# SynthOS — Product Requirements Document (PRD)

**Status:** Shipped (v1.0) · **Owner:** Product & AI Platform · **Last Updated:** 2026-12-30

## 1. Executive Summary
**SynthOS** is a standalone AI research and analytics operating system that unifies hybrid document RAG (PDF, TXT, URLs), read-only Text-to-SQL over CSV/Excel spreadsheets, deterministic claim & citation verification, and admin-grade observability under a minimalist dark-first UI (`#0A0A0A` / `#4ADE80`).

## 2. Target Personas
| Persona | Goal | Pain Point Solved |
| --- | --- | --- |
| **Research Analyst** | Cross-reference 10–50 PDFs, URLs, and notes with verifiable citations | Eliminates manual page hunting and unverified LLM claims |
| **Data / Ops Lead** | Ask natural-language questions over CSV/Excel exports alongside qualitative docs | Removes context-switching between BI tools and chat assistants |
| **AI Platform Admin** | Monitor latency, token budgets, negative feedback, and eval regressions | Provides a single control plane for cost, quality, and activation |

## 3. Core User Stories
1. As a researcher, I can upload PDFs, TXT files, and URLs into collections and receive cited answers linked directly to `PdfPreview`.
2. As an analyst, I can upload `.csv` / `.xlsx` datasets and ask aggregation/ranking questions answered via validated read-only `SELECT` queries.
3. As a skeptical reader, I can see which numerical claims and `[n]` citations are verified against source chunks before acting on an answer.
4. As a user, I can rate answers (thumbs up/down) so low-quality responses surface in the Admin Dashboard.
5. As an admin, I can track P95 latency, negative-feedback rate, tokens/query, the 4-stage User Activation Funnel, and automated RAG evaluation gates.

## 4. Success Metrics
| Type | Metric | Target |
| --- | --- | --- |
| **North Star** | Weekly Active Researchers with ≥1 verified cited query or SQL query | Growth QoQ |
| **Quality** | Golden Eval Pass Rate (`backend/evals/run_evals.py`) | ≥ 85% |
| **Quality** | Citation Accuracy / Context Recall / Faithfulness | ≥ 90% / ≥ 85% / ≥ 75% |
| **Reliability** | P95 Query Latency (end-to-end) | ≤ 6,000 ms |
| **Safety** | Unverified Write SQL Executions | 0 (enforced via AST/regex + `?mode=ro`) |
| **Guardrail** | Negative Feedback Rate | ≤ 15% |
| **Cost** | Average Tokens per Query | ≤ 4,500 tokens |

## 5. Key Architectural Trade-Offs
- **SQLite (`?mode=ro`) vs. External Postgres for CSV/XLSX:** SQLite enables zero-infrastructure local ingestion, fast aggregation, and strict read-only URI isolation for single-node deployments while keeping Supabase/PostgreSQL ready for multi-tenant metadata.
- **Deterministic Claim Verification vs. Secondary LLM Judge:** Regex/lexical verification adds <5 ms latency and $0 marginal token cost per query while catching hallucinated numbers and out-of-range `[n]` citations reliably.
- **Single-Key Gemini Default (`FORCE_MISTRAL=false`):** Guarantees frictionless local onboarding with only `GEMINI_API_KEY`; optional Mistral, Tavily, Exa, and Jina keys degrade gracefully when unset.

## 6. Out of Scope (v1.0)
- Real-time collaborative multi-cursor note editing
- Arbitrary write-enabled SQL mutations or external warehouse connectors (Snowflake/BigQuery)
- Automated fine-tuning of cross-encoder rerankers
