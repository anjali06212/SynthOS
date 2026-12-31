# SynthOS — RAG Evaluation Framework

**Linked Suite:** `backend/evals/run_evals.py` · **Golden Set:** `backend/evals/golden_set.json` (28 cases) · **Report:** `backend/evals/latest_report.json`

## 1. Golden Dataset Composition
| Category | Count | Purpose |
| --- | --- | --- |
| `single_chunk` | 12 | Direct factual recall from a single authoritative chunk with exact `[n]` citation |
| `multi_hop` | 10 | Synthesis across 2–3 chunks covering architecture, Text-to-SQL, verification, and PMO |
| `unanswerable` | 6 | Out-of-scope queries verifying abstention and zero fabricated citations |

## 2. Evaluation Rubric
| Metric | Definition | Formula / Check |
| --- | --- | --- |
| **Context Recall** | Are the expected facts present in the retrieved context? | `expected_facts_hit / len(expected_facts)` |
| **Faithfulness** | Is the generated answer grounded in the context (or properly abstaining for unanswerable)? | Token grounding overlap (answerable) or abstention phrase match (unanswerable) |
| **Citation Accuracy** | Do all inline `[n]` markers reference valid in-range context blocks? | `valid_citations / total_citations` (`1.0` if unanswerable has 0 citations) |
| **Retrieval Latency** | Time to evaluate/retrieve each benchmark case | Avg & P95 in milliseconds |

## 3. Failure Taxonomy
| Failure Code | Description | Primary Mitigation |
| --- | --- | --- |
| `RET-MISS` | Expected fact absent from top-K chunks | Tune `chunk_size`/`chunk_overlap`, enable `hybrid` RRF mode |
| `GEN-HALLUC` | Claimed number or entity absent from context | `verify_claims_and_citations` in `validation_node.py` |
| `CITE-BAD` | Out-of-range `[n]` index or missing citation | Post-generation filtering in `generate_node._extract_cited_sources` |
| `ABST-FAIL` | Assistant answers an unanswerable question with fabricated facts | Strengthen `GENERATION_PROMPT` abstention guidance |
| `SQL-UNSAFE` | Generated SQL contains DDL/DML, comments, or stacked statements | Hard block in `sql_store.validate_readonly_sql` |

## 4. Release-Gate Thresholds
A release passes the automated gate in `/admin/evals` and CI when **all** hold:
- **Pass Rate:** ≥ `0.85` (85%)
- **Avg Faithfulness:** ≥ `0.75` (75%)
- **Avg Context Recall:** ≥ `0.85` (85%)
- **Avg Citation Accuracy:** ≥ `0.90` (90%)

Run locally:
```bash
cd backend
python -m evals.run_evals
```
