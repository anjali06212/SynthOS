import { useRef, useState } from "react"
import { ArrowUp, Loader2, Plus, Square } from "lucide-react"

import type { RetrievalMode } from "@/features/chat/api"
import { Button } from "@/shared/components/ui/button"

interface ChatInputProps {
  disabled: boolean
  isStreaming?: boolean
  uploadStatus?: string | null
  uploadError?: string | null
  onSend: (message: string, retrievalMode: RetrievalMode) => void
  onStop?: () => void
  onFileSelected?: (files: FileList) => void
}

function ChatInput({
  disabled,
  isStreaming = false,
  uploadStatus = null,
  uploadError = null,
  onSend,
  onStop,
  onFileSelected,
}: ChatInputProps) {
  const [value, setValue] = useState("")
  const fileInputRef = useRef<HTMLInputElement>(null)

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (isStreaming) {
      onStop?.()
      return
    }
    const trimmed = value.trim()
    if (!trimmed || disabled) return
    onSend(trimmed, "hybrid")
    setValue("")
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    if (e.target.files && e.target.files.length > 0) {
      onFileSelected?.(e.target.files)
    }
    e.target.value = ""
  }

  return (
    <form onSubmit={handleSubmit} className="border-t border-border p-3">
      {(uploadStatus || uploadError) && (
        <div className="mb-2 flex items-center">
          {uploadStatus ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-teal/15 px-2.5 py-0.5 font-mono text-[0.7rem] text-teal">
              <Loader2 className="size-3 animate-spin" />
              {uploadStatus}
            </span>
          ) : (
            <span
              role="alert"
              className="inline-flex items-center gap-1.5 rounded-full bg-destructive/15 px-2.5 py-0.5 font-mono text-[0.7rem] text-destructive"
            >
              {uploadError}
            </span>
          )}
        </div>
      )}

      <div className="flex items-center gap-2 rounded-full border border-input bg-background px-2 py-1 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50">
        {onFileSelected && (
          <>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.txt,.csv,.xlsx"
              onChange={handleFileChange}
              className="hidden"
              aria-label="Upload file"
            />
            <Button
              type="button"
              size="icon-sm"
              variant="ghost"
              className="shrink-0 rounded-full text-muted-foreground hover:bg-muted hover:text-ink"
              onClick={() => fileInputRef.current?.click()}
              aria-label="Attach file"
              title="Upload PDF, TXT, CSV, or XLSX"
            >
              <Plus className="size-4" />
            </Button>
          </>
        )}

        <input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Ask anything…"
          disabled={disabled && !isStreaming}
          className="h-9 flex-1 bg-transparent px-1 text-sm text-ink outline-none placeholder:text-muted-foreground disabled:opacity-60"
        />

        {isStreaming ? (
          <Button
            type="button"
            size="icon"
            onClick={() => onStop?.()}
            className="shrink-0 rounded-full bg-ink text-paper hover:bg-ink/90"
            aria-label="Stop generating"
            title="Stop generating"
          >
            <Square className="size-3.5 fill-current" />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            className="shrink-0 rounded-full bg-teal text-[#0A0A0A] hover:bg-teal/90"
            disabled={disabled || !value.trim()}
            aria-label="Send message"
          >
            <ArrowUp className="size-4" />
          </Button>
        )}
      </div>
    </form>
  )
}

export default ChatInput
