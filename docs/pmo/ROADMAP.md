# SynthOS — Phased Delivery Roadmap

## Release Phases & Sprint Milestones

| Priority | Phase | Sprint | Scope | Key Acceptance Criteria |
| --- | --- | --- | --- | --- |
| **P0** | Rebrand & UI Redesign | Sprint 1 | Rename OmniResearch → SynthOS, geometric SVG logo/favicon, typography (`Space Grotesk`, `Inter`, `JetBrains Mono`), Dark/Light theme overhaul | Zero stray OmniResearch references in app code; Dark Mode default (`#0A0A0A` / `#4ADE80`) |
| **P0** | Hybrid Text-to-SQL | Sprint 2 | `.csv`/`.xlsx` ingestion into SQLite, `router_node` SQL detection, `sql_node` read-only validation, tabular rendering in chat | Non-SELECT queries rejected; max 100 rows enforced; Markdown/SQL table rendered |
| **P0** | RAG Eval & Guardrails | Sprint 3 | 28-case golden set, offline eval runner, claim & citation verifier, verified badge linking to `PdfPreview` | Release gate passes ≥85%; unit tests cover `sql_node`, `validation_node`, and eval runner |
| **P1** | Admin Observability & PMO | Sprint 4 | Thumbs up/down feedback API & UI, P95 latency / feedback rate / tokens-per-query / 4-stage funnel, Evaluations admin tab, PRD/RAID/Jira CSV | All 4 Epics and 18 Stories documented; CI checks, pytest, and vitest green |
| **P2** | Future Enhancements | Backlog | Optional LLM-as-a-Judge mode in evals, multi-table SQL joins across projects, scheduled regression alerts | Deferred to post-v1.0 |

## Jira Issue Key → Commit Prefix Mapping

| Key | Epic / Work Item | Type | Priority |
| --- | --- | --- | --- |
| `SYN-1` | Rebrand & UI Redesign | Epic | High |
| `SYN-2` | Replace OmniResearch branding across repo | Story | High |
| `SYN-3` | Create custom geometric SynthOS SVG logo & favicon | Task | High |
| `SYN-4` | Update typography to Space Grotesk, Inter, JetBrains Mono | Task | Medium |
| `SYN-5` | Overhaul CSS theme tokens & default Dark Mode | Story | High |
| `SYN-6` | Hybrid Text-to-SQL | Epic | High |
| `SYN-7` | Extend collection ingestion for CSV/XLSX into SQLite | Story | High |
| `SYN-8` | Implement read-only SQL validator & executor (`sql_store.py`) | Story | High |
| `SYN-9` | Add `sql_node.py` and extend `router_node.py` routing | Story | High |
| `SYN-10` | Render SQL query results and tabular data in `ChatMessageBubble.tsx` | Story | Medium |
| `SYN-11` | RAG Eval & Guardrails | Epic | High |
| `SYN-12` | Author 28-case golden evaluation dataset | Task | High |
| `SYN-13` | Build offline RAG evaluation runner (`backend/evals/run_evals.py`) | Story | High |
| `SYN-14` | Upgrade `validation_node.py` with claim & citation verification | Story | High |
| `SYN-15` | Highlight verified citations in chat & link to `PdfPreview.tsx` | Story | Medium |
| `SYN-16` | Admin Observability & PMO | Epic | Medium |
| `SYN-17` | Add thumbs up/down feedback endpoint & chat controls | Story | Medium |
| `SYN-18` | Add P95 latency, feedback rate, tokens/query & Activation Funnel | Story | High |
| `SYN-19` | Build Admin Evaluations tab (`EvaluationsTab.tsx`) | Story | Medium |
| `SYN-20` | Deliver PRD, Eval Framework, Roadmap, RAID Log & Jira CSV | Task | High |
| `SYN-21` | Add unit tests for `sql_node`, `validation_node`, and eval runner | Task | High |
| `SYN-22` | Cleanup upstream files, preserve Apache-2.0 attribution & init git | Task | Medium |
