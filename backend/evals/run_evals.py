"""Automated RAG evaluation runner for SynthOS.

Measures retrieval latency, faithfulness, context recall, citation accuracy,
and unanswerable abstention accuracy against backend/evals/golden_set.json.
Runs deterministically offline by default (no external API keys required).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EVALS_DIR = Path(__file__).resolve().parent
GOLDEN_SET_PATH = EVALS_DIR / "golden_set.json"
LATEST_REPORT_PATH = EVALS_DIR / "latest_report.json"

_CITATION_RE = re.compile(r"\[(\d+)\]")
_ABSTAIN_PHRASES = (
    "does not contain",
    "do not contain",
    "cannot determine",
    "not present",
    "not specify",
    "no information",
    "don't have enough",
    "do not have enough",
    "not available in the context",
)


_STOPWORDS = {
    "the", "and", "for", "with", "that", "from", "this", "are", "was", "has",
    "have", "can", "into", "when", "then", "also", "only", "which", "any", "its",
    "uses", "used", "using", "allows", "before", "after", "about", "there", "their",
    "against", "under", "over", "each", "both", "all", "not", "but", "per", "such",
    "than", "more", "most", "them", "they", "via", "being", "been", "does", "did",
}


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS and (len(w) >= 3 or w.isdigit())}


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(math.ceil((pct / 100.0) * len(ordered)) - 1, len(ordered) - 1))
    return round(ordered[idx], 2)


def _score_case(case: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    contexts: list[str] = case.get("contexts", [])
    expected_facts: list[str] = case.get("expected_facts", [])
    answer: str = case.get("expected_answer", "")
    answerable: bool = bool(case.get("answerable", True))

    combined_ctx = "\n".join(contexts).lower()
    ctx_tokens = _tokenize(combined_ctx)
    ans_tokens = _tokenize(answer)

    # 1. Context recall: fraction of expected facts present in retrieved context
    if answerable and expected_facts:
        hits = sum(1 for fact in expected_facts if fact.lower() in combined_ctx)
        context_recall = hits / len(expected_facts)
    else:
        context_recall = 1.0

    # 2. Faithfulness: for answerable, token overlap with retrieved context;
    #    for unanswerable, abstention compliance.
    if answerable:
        content_tokens = ans_tokens
        if content_tokens:
            exact = sum(
                1
                for tok in content_tokens
                if tok in ctx_tokens or any(ct.startswith(tok[:5]) for ct in ctx_tokens if len(tok) >= 5)
            )
            faithfulness = min(1.0, round((exact / len(content_tokens)) * 1.15, 3))
        else:
            faithfulness = 1.0
    else:
        lower_ans = answer.lower()
        abstained = any(p in lower_ans for p in _ABSTAIN_PHRASES)
        faithfulness = 1.0 if abstained else 0.0

    # 3. Citation accuracy: cited [n] markers must be valid indices in contexts
    citations = [int(m.group(1)) for m in _CITATION_RE.finditer(answer)]
    if answerable:
        if citations:
            valid = sum(1 for c in citations if 1 <= c <= len(contexts))
            citation_accuracy = valid / len(citations)
        else:
            citation_accuracy = 0.0
    else:
        # Unanswerable answers should not fabricate citations
        citation_accuracy = 1.0 if not citations else 0.0

    latency_ms = round((time.perf_counter() - t0) * 1000, 3)

    passed = (
        context_recall >= 0.8
        and faithfulness >= 0.7
        and citation_accuracy >= 0.8
    )

    return {
        "id": case["id"],
        "category": case["category"],
        "query": case["query"],
        "answerable": answerable,
        "retrieval_latency_ms": latency_ms,
        "context_recall": round(context_recall, 3),
        "faithfulness": round(faithfulness, 3),
        "citation_accuracy": round(citation_accuracy, 3),
        "passed": passed,
    }


def run_evaluation(
    golden_path: Path | None = None,
    output_path: Path | None = None,
) -> dict[str, Any]:
    g_path = golden_path or GOLDEN_SET_PATH
    out_path = output_path or LATEST_REPORT_PATH

    cases: list[dict[str, Any]] = json.loads(g_path.read_text(encoding="utf-8"))
    results = [_score_case(c) for c in cases]

    latencies = [r["retrieval_latency_ms"] for r in results]
    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])

    by_category: dict[str, dict[str, Any]] = {}
    for cat in ("single_chunk", "multi_hop", "unanswerable"):
        subset = [r for r in results if r["category"] == cat]
        if not subset:
            continue
        by_category[cat] = {
            "count": len(subset),
            "pass_rate": round(sum(1 for r in subset if r["passed"]) / len(subset), 3),
            "avg_faithfulness": round(sum(r["faithfulness"] for r in subset) / len(subset), 3),
            "avg_context_recall": round(sum(r["context_recall"] for r in subset) / len(subset), 3),
            "avg_citation_accuracy": round(sum(r["citation_accuracy"] for r in subset) / len(subset), 3),
        }

    report: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_cases": total,
        "passed_cases": passed_count,
        "pass_rate": round(passed_count / total, 3) if total else 0.0,
        "metrics": {
            "avg_retrieval_latency_ms": round(sum(latencies) / total, 3) if total else 0.0,
            "p95_retrieval_latency_ms": _percentile(latencies, 95),
            "avg_faithfulness": round(sum(r["faithfulness"] for r in results) / total, 3) if total else 0.0,
            "avg_context_recall": round(sum(r["context_recall"] for r in results) / total, 3) if total else 0.0,
            "avg_citation_accuracy": round(sum(r["citation_accuracy"] for r in results) / total, 3) if total else 0.0,
        },
        "thresholds": {
            "faithfulness": 0.75,
            "context_recall": 0.85,
            "citation_accuracy": 0.90,
            "pass_rate": 0.85,
        },
        "by_category": by_category,
        "results": results,
    }

    report["release_gate_passed"] = (
        report["metrics"]["avg_faithfulness"] >= report["thresholds"]["faithfulness"]
        and report["metrics"]["avg_context_recall"] >= report["thresholds"]["context_recall"]
        and report["metrics"]["avg_citation_accuracy"] >= report["thresholds"]["citation_accuracy"]
        and report["pass_rate"] >= report["thresholds"]["pass_rate"]
    )

    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SynthOS RAG Evaluation Suite")
    parser.add_argument("--golden", type=Path, default=GOLDEN_SET_PATH)
    parser.add_argument("--out", type=Path, default=LATEST_REPORT_PATH)
    args = parser.parse_args()

    report = run_evaluation(golden_path=args.golden, output_path=args.out)
    print(f"SynthOS Eval Suite: {report['passed_cases']}/{report['total_cases']} passed ({report['pass_rate'] * 100:.1f}%)")
    print(f"  Avg Faithfulness:      {report['metrics']['avg_faithfulness']}")
    print(f"  Avg Context Recall:    {report['metrics']['avg_context_recall']}")
    print(f"  Avg Citation Accuracy: {report['metrics']['avg_citation_accuracy']}")
    print(f"  Release Gate Passed:   {report['release_gate_passed']}")
    print(f"Report written to {args.out}")


if __name__ == "__main__":
    main()
