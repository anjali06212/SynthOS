import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCircle2, Play, XCircle } from "lucide-react"

import { getLatestEval, runEvalSuite } from "@/features/admin/api"
import MetricCard from "@/features/admin/components/MetricCard"
import { Button } from "@/shared/components/ui/button"

function EvaluationsTab() {
  const queryClient = useQueryClient()
  const evalQuery = useQuery({
    queryKey: ["admin-evals-latest"],
    queryFn: getLatestEval,
  })

  const runMutation = useMutation({
    mutationFn: runEvalSuite,
    onSuccess: (report) => {
      queryClient.setQueryData(["admin-evals-latest"], report)
    },
  })

  const report = evalQuery.data

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-base font-medium text-ink">
            Automated RAG Evaluation Suite
          </h2>
          <p className="text-xs text-muted-foreground">
            Golden benchmark across single-chunk, multi-hop, and unanswerable queries
            (`backend/evals/golden_set.json`).
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          onClick={() => runMutation.mutate()}
          disabled={runMutation.isPending}
          className="bg-teal text-[#0A0A0A] hover:bg-teal/90"
        >
          <Play className="mr-1.5 size-3.5" />
          {runMutation.isPending ? "Running..." : "Run Evaluation Suite"}
        </Button>
      </div>

      {evalQuery.isLoading && <p className="text-sm text-muted-foreground">Loading report...</p>}
      {evalQuery.isError && (
        <p className="text-sm text-destructive">Failed to load evaluation report.</p>
      )}

      {report && (
        <>
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3">
            {report.release_gate_passed ? (
              <CheckCircle2 className="size-5 text-teal" />
            ) : (
              <XCircle className="size-5 text-destructive" />
            )}
            <div>
              <p className="text-sm font-medium text-ink">
                Release Gate: {report.release_gate_passed ? "PASSED" : "FAILED"}
              </p>
              <p className="font-mono text-xs text-muted-foreground">
                {report.passed_cases}/{report.total_cases} cases passed (
                {(report.pass_rate * 100).toFixed(1)}%) · Last run:{" "}
                {new Date(report.timestamp).toLocaleString()}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Faithfulness"
              value={`${(report.metrics.avg_faithfulness * 100).toFixed(1)}%`}
              delta={`Target ≥ ${(report.thresholds.faithfulness * 100).toFixed(0)}%`}
              color="teal"
            />
            <MetricCard
              label="Context Recall"
              value={`${(report.metrics.avg_context_recall * 100).toFixed(1)}%`}
              delta={`Target ≥ ${(report.thresholds.context_recall * 100).toFixed(0)}%`}
              color="teal"
            />
            <MetricCard
              label="Citation Accuracy"
              value={`${(report.metrics.avg_citation_accuracy * 100).toFixed(1)}%`}
              delta={`Target ≥ ${(report.thresholds.citation_accuracy * 100).toFixed(0)}%`}
              color="teal"
            />
            <MetricCard
              label="P95 Eval Latency"
              value={`${report.metrics.p95_retrieval_latency_ms} ms`}
              delta={`Avg: ${report.metrics.avg_retrieval_latency_ms} ms`}
              color="ink"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {Object.entries(report.by_category).map(([cat, stats]) => (
              <div key={cat} className="rounded-xl border border-border bg-surface p-4">
                <p className="font-mono text-[0.7rem] tracking-wide text-teal uppercase">
                  {cat.replace("_", " ")}
                </p>
                <p className="mt-1 font-mono text-xl font-semibold text-ink">
                  {(stats.pass_rate * 100).toFixed(1)}% pass
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {stats.count} cases · Faithfulness {(stats.avg_faithfulness * 100).toFixed(0)}% ·
                  Recall {(stats.avg_context_recall * 100).toFixed(0)}%
                </p>
              </div>
            ))}
          </div>

          <div className="overflow-x-auto rounded-xl border border-border bg-surface">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/50 text-left text-xs text-muted-foreground">
                  <th className="px-3 py-2 font-medium">ID</th>
                  <th className="px-3 py-2 font-medium">Category</th>
                  <th className="px-3 py-2 font-medium">Query</th>
                  <th className="px-3 py-2 font-medium">Recall</th>
                  <th className="px-3 py-2 font-medium">Faithfulness</th>
                  <th className="px-3 py-2 font-medium">Citations</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {report.results.map((r) => (
                  <tr key={r.id} className="border-b border-border/60 last:border-0">
                    <td className="px-3 py-2 font-mono text-xs text-teal">{r.id}</td>
                    <td className="px-3 py-2 font-mono text-xs text-muted-foreground">
                      {r.category}
                    </td>
                    <td className="max-w-xs truncate px-3 py-2 text-xs text-ink" title={r.query}>
                      {r.query}
                    </td>
                    <td className="px-3 py-2 font-mono text-xs">
                      {(r.context_recall * 100).toFixed(0)}%
                    </td>
                    <td className="px-3 py-2 font-mono text-xs">
                      {(r.faithfulness * 100).toFixed(0)}%
                    </td>
                    <td className="px-3 py-2 font-mono text-xs">
                      {(r.citation_accuracy * 100).toFixed(0)}%
                    </td>
                    <td className="px-3 py-2">
                      {r.passed ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-teal/15 px-2 py-0.5 font-mono text-[0.65rem] text-teal">
                          PASS
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-destructive/15 px-2 py-0.5 font-mono text-[0.65rem] text-destructive">
                          FAIL
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

export default EvaluationsTab
