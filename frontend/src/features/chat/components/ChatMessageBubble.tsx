import { useState } from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import {
  BookmarkPlus,
  Check,
  CheckCircle2,
  Database,
  ExternalLink,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react"

import {
  submitMessageFeedback,
  type Source,
  type SqlResult,
  type VerificationReport,
} from "@/features/chat/api"
import { shortenUrl } from "@/shared/lib/shortenUrl"
import { cn } from "@/shared/lib/utils"
import { Button } from "@/shared/components/ui/button"
import SaveToNoteDialog from "@/features/notes/components/SaveToNoteDialog"
import ItemContentModal from "@/features/collections/components/ItemContentModal"

interface ChatMessageBubbleProps {
  role: "user" | "assistant" | string
  content: string
  sources?: Source[] | null
  sqlResult?: SqlResult | null
  verification?: VerificationReport | null
  chatId?: string
  messageId?: string
  projectId?: string
}

function isUrl(value: string): boolean {
  try {
    new URL(value)
    return true
  } catch {
    return false
  }
}

function fileSourceType(sourceName: string): "pdf" | "txt" {
  return sourceName.toLowerCase().endsWith(".pdf") ? "pdf" : "txt"
}

function ChatMessageBubble({
  role,
  content,
  sources,
  sqlResult,
  verification,
  chatId,
  messageId,
  projectId,
}: ChatMessageBubbleProps) {
  const isUser = role === "user"
  const canSave = !isUser && !!messageId && !!projectId
  const canFeedback = !isUser && !!messageId && !!chatId

  const [saveDialogOpen, setSaveDialogOpen] = useState(false)
  const [justSaved, setJustSaved] = useState(false)
  const [previewSource, setPreviewSource] = useState<Source | null>(null)
  const [feedback, setFeedback] = useState<1 | -1 | null>(null)
  const [feedbackPending, setFeedbackPending] = useState(false)

  function handleSaved() {
    setJustSaved(true)
    window.setTimeout(() => setJustSaved(false), 2000)
  }

  async function handleFeedback(rating: 1 | -1) {
    if (!chatId || !messageId || feedbackPending) return
    setFeedbackPending(true)
    setFeedback(rating)
    try {
      await submitMessageFeedback(chatId, messageId, rating)
    } catch {
      // Keep UI responsive even if feedback table migration hasn't been run yet.
    } finally {
      setFeedbackPending(false)
    }
  }

  const verifiedCount = sources?.filter((s) => s.verified).length ?? 0

  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "group/bubble relative max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
          isUser
            ? "bg-teal text-[#0A0A0A] font-medium"
            : "bg-surface text-ink border border-border",
        )}
      >
        {canSave && (
          <Button
            type="button"
            size="icon-xs"
            variant="ghost"
            className="absolute top-1.5 right-1.5 opacity-100 md:opacity-0 md:group-hover/bubble:opacity-100"
            onClick={() => setSaveDialogOpen(true)}
            aria-label="Save to note"
            title="Save to note"
          >
            {justSaved ? (
              <Check className="size-3.5 text-teal" />
            ) : (
              <BookmarkPlus className="size-3.5" />
            )}
          </Button>
        )}

        {isUser ? (
          <p className="whitespace-pre-wrap">{content}</p>
        ) : (
          <>
            <div
              className={cn(
                "[&>*:first-child]:mt-0 [&>*:last-child]:mb-0",
                canSave && "pr-6",
                "[&_p]:my-2 [&_ul]:my-2 [&_ol]:my-2 [&_ul]:list-disc [&_ol]:list-decimal [&_li]:my-0.5",
                "[&_ul]:pl-5 [&_ol]:pl-5 [&_strong]:font-semibold",
                "[&_a]:text-teal [&_a]:underline [&_a]:underline-offset-2",
                "[&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs",
                "[&_pre]:my-2 [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-[#0A0A0A] [&_pre]:p-3 [&_pre]:text-xs [&_pre]:text-[#F3F4F6] [&_pre]:border [&_pre]:border-border",
                "[&_pre_code]:bg-transparent [&_pre_code]:p-0",
                "[&_table]:my-2 [&_table]:w-full [&_table]:border-collapse [&_table]:text-xs",
                "[&_th]:border [&_th]:border-border [&_th]:bg-muted/60 [&_th]:px-2.5 [&_th]:py-1.5 [&_th]:text-left [&_th]:font-medium",
                "[&_td]:border [&_td]:border-border [&_td]:px-2.5 [&_td]:py-1.5 [&_td]:font-mono",
              )}
            >
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
            </div>

            {sqlResult && sqlResult.columns && sqlResult.columns.length > 0 && (
              <div className="mt-3 rounded-lg border border-border bg-paper/70 p-2.5">
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-mono text-[0.65rem] tracking-wide text-teal uppercase">
                    <Database className="size-3" />
                    SQL Query Result ({sqlResult.row_count} rows)
                  </span>
                </div>
                {sqlResult.sql && (
                  <pre className="mb-2 overflow-x-auto rounded border border-border bg-[#0A0A0A] px-2.5 py-1.5 font-mono text-[0.7rem] text-[#4ADE80]">
                    {sqlResult.sql}
                  </pre>
                )}
                <div className="overflow-x-auto rounded border border-border">
                  <table className="w-full border-collapse text-xs">
                    <thead>
                      <tr className="bg-muted/60 text-left">
                        {sqlResult.columns.map((col) => (
                          <th
                            key={col}
                            className="border-b border-border px-2.5 py-1.5 font-mono font-medium text-ink"
                          >
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {sqlResult.rows.slice(0, 25).map((row, idx) => (
                        <tr key={idx} className="border-b border-border/60 last:border-0">
                          {row.map((val, cIdx) => (
                            <td
                              key={cIdx}
                              className="px-2.5 py-1.5 font-mono text-[0.72rem] text-ink/90"
                            >
                              {val === null || val === undefined ? "—" : String(val)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {verification && verification.total_claims > 0 && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[0.7rem]">
                <span
                  className={cn(
                    "inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono",
                    verification.score >= 0.8
                      ? "bg-teal/15 text-teal"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  <CheckCircle2 className="size-3" />
                  Claims verified: {verification.verified_claims}/{verification.total_claims} (
                  {Math.round(verification.score * 100)}%)
                </span>
              </div>
            )}

            {sources && sources.length > 0 && (
              <div className="mt-2 border-t border-border pt-2">
                <div className="mb-1 flex items-center justify-between">
                  <p className="font-mono text-[0.65rem] tracking-wide text-muted-foreground uppercase">
                    Sources
                  </p>
                  {verifiedCount > 0 && (
                    <span className="font-mono text-[0.65rem] text-teal">
                      {verifiedCount} verified
                    </span>
                  )}
                </div>
                <ul className="space-y-1">
                  {sources.map((s) => (
                    <li key={s.index} className="flex items-start gap-1.5 text-xs">
                      <span
                        className={cn(
                          "shrink-0 font-mono",
                          s.verified ? "text-teal font-medium" : "text-muted-foreground",
                        )}
                      >
                        [{s.index}]
                      </span>
                      {s.verified && (
                        <CheckCircle2
                          className="mt-0.5 size-3 shrink-0 text-teal"
                          aria-label="Verified citation"
                        />
                      )}
                      {isUrl(s.source_name) ? (
                        <a
                          href={s.source_name}
                          target="_blank"
                          rel="noopener noreferrer"
                          title={s.source_name}
                          className="inline-flex min-w-0 items-center gap-1 text-teal hover:underline"
                        >
                          <span className="truncate">{shortenUrl(s.source_name)}</span>
                          <ExternalLink className="size-2.5 shrink-0" />
                        </a>
                      ) : s.collection_id && s.item_id ? (
                        <button
                          type="button"
                          onClick={() => setPreviewSource(s)}
                          title={s.source_name}
                          className={cn(
                            "min-w-0 truncate text-left hover:underline",
                            s.verified
                              ? "rounded bg-teal/10 px-1 font-medium text-teal"
                              : "text-teal",
                          )}
                        >
                          {s.source_name}
                        </button>
                      ) : (
                        <span className="truncate text-muted-foreground">{s.source_name}</span>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {canFeedback && (
              <div className="mt-2 flex items-center gap-1 border-t border-border/60 pt-1.5">
                <button
                  type="button"
                  onClick={() => handleFeedback(1)}
                  aria-label="Helpful response"
                  title="Helpful response"
                  className={cn(
                    "rounded p-1 transition-colors hover:bg-muted",
                    feedback === 1 ? "text-teal" : "text-muted-foreground",
                  )}
                >
                  <ThumbsUp className="size-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => handleFeedback(-1)}
                  aria-label="Unhelpful response"
                  title="Unhelpful response"
                  className={cn(
                    "rounded p-1 transition-colors hover:bg-muted",
                    feedback === -1 ? "text-destructive" : "text-muted-foreground",
                  )}
                >
                  <ThumbsDown className="size-3.5" />
                </button>
                {feedback !== null && (
                  <span className="ml-1 font-mono text-[0.65rem] text-muted-foreground">
                    Thanks for your feedback
                  </span>
                )}
              </div>
            )}
          </>
        )}
      </div>

      {!isUser && messageId && projectId && (
        <SaveToNoteDialog
          open={saveDialogOpen}
          onOpenChange={setSaveDialogOpen}
          projectId={projectId}
          messageId={messageId}
          onSaved={handleSaved}
        />
      )}

      {!isUser && (
        <ItemContentModal
          collectionId={previewSource?.collection_id ?? ""}
          item={
            previewSource?.item_id
              ? {
                  id: previewSource.item_id,
                  name: previewSource.source_name,
                  source_type: fileSourceType(previewSource.source_name),
                }
              : null
          }
          onOpenChange={(open) => {
            if (!open) setPreviewSource(null)
          }}
          highlightText={previewSource?.content}
        />
      )}
    </div>
  )
}

export default ChatMessageBubble
