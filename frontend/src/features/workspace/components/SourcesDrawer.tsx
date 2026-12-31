import { useEffect, useRef, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Download, FileText, X } from "lucide-react"

import { listCollectionItems, listCollections } from "@/features/collections/api"
import { API_BASE_URL } from "@/shared/lib/apiClient"
import { Button } from "@/shared/components/ui/button"

interface SourcesDrawerProps {
  projectId: string
  chatId?: string | null
  open: boolean
  onClose: () => void
}

const MIN_WIDTH = 260
const MAX_WIDTH = 640
const DEFAULT_WIDTH = 340

function SourcesDrawer({ projectId, chatId, open, onClose }: SourcesDrawerProps) {
  const [width, setWidth] = useState(DEFAULT_WIDTH)
  const draggingRef = useRef(false)

  useEffect(() => {
    function handleMouseMove(e: MouseEvent) {
      if (!draggingRef.current) return
      const next = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, window.innerWidth - e.clientX))
      setWidth(next)
    }
    function handleMouseUp() {
      draggingRef.current = false
    }
    window.addEventListener("mousemove", handleMouseMove)
    window.addEventListener("mouseup", handleMouseUp)
    return () => {
      window.removeEventListener("mousemove", handleMouseMove)
      window.removeEventListener("mouseup", handleMouseUp)
    }
  }, [])

  const { data: collections = [] } = useQuery({
    queryKey: ["collections", projectId],
    queryFn: () => listCollections(projectId),
    enabled: !!projectId,
    staleTime: 60_000,
  })

  const chatCollection = chatId ? collections.find((c) => c.name === `chat:${chatId}`) : null

  const { data: items = [], isLoading } = useQuery({
    queryKey: ["collection-items", chatCollection?.id],
    queryFn: () => listCollectionItems(chatCollection!.id),
    enabled: !!chatCollection?.id,
    staleTime: 60_000,
  })

  if (!open) return null

  return (
    <aside
      style={{ width: `${width}px` }}
      className="relative flex h-full shrink-0 flex-col border-l border-border bg-surface"
      aria-label="Chat Sources"
    >
      {/* Draggable resize handle */}
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize sources panel"
        onMouseDown={() => {
          draggingRef.current = true
        }}
        className="absolute top-0 bottom-0 -left-1 z-10 w-2 cursor-col-resize hover:bg-teal/40 transition-colors"
      />

      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <h2 className="font-display text-sm font-medium text-ink">Sources</h2>
        <Button
          type="button"
          size="icon-xs"
          variant="ghost"
          onClick={onClose}
          aria-label="Close sources panel"
        >
          <X className="size-4" />
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto p-3">
        {!chatId ? (
          <p className="py-8 text-center text-xs text-muted-foreground">
            Select a chat to view its uploaded files.
          </p>
        ) : isLoading ? (
          <p className="py-8 text-center text-xs text-muted-foreground">Loading files…</p>
        ) : items.length === 0 ? (
          <p className="py-8 text-center text-xs text-muted-foreground">
            No files uploaded in this chat yet. Click <span className="font-mono">+</span> in the
            chat input to attach PDF, TXT, CSV, or XLSX files.
          </p>
        ) : (
          <ul className="space-y-2">
            {items.map((item) => (
              <li
                key={item.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-border bg-paper/70 px-3 py-2"
              >
                <div className="flex min-w-0 items-center gap-2">
                  <FileText className="size-4 shrink-0 text-teal" />
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-ink" title={item.name}>
                      {item.name}
                    </p>
                    <p className="font-mono text-[0.65rem] text-muted-foreground uppercase">
                      {item.source_type} · {item.status}
                    </p>
                  </div>
                </div>
                {item.storage_path ? (
                  <a
                    href={`${API_BASE_URL}/collections/${item.collection_id}/items/${item.id}/download`}
                    download={item.name}
                    className="inline-flex shrink-0 items-center justify-center rounded-md border border-border p-1.5 text-muted-foreground transition-colors hover:border-teal hover:text-teal"
                    title={`Download ${item.name}`}
                    aria-label={`Download ${item.name}`}
                  >
                    <Download className="size-3.5" />
                  </a>
                ) : (
                  <span className="shrink-0 rounded-md bg-muted px-2 py-1 font-mono text-[0.65rem] text-muted-foreground">
                    Re-upload required
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  )
}

export default SourcesDrawer
