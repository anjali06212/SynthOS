import { useEffect, useMemo, useRef, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { AlertTriangle, MessageSquare, Radar, X } from "lucide-react"

import { listMessages, type Message, type RetrievalMode } from "@/features/chat/api"
import {
  createCollection,
  generateItemBlindSpots,
  listCollectionItems,
  listCollections,
  uploadCollectionFiles,
  type BlindSpot,
} from "@/features/collections/api"
import { useChatStream } from "@/features/chat/hooks/useChatStream"
import { ApiError } from "@/shared/lib/apiClient"
import ChatMessageBubble from "@/features/chat/components/ChatMessageBubble"
import ChatInput from "@/features/chat/components/ChatInput"
import QuotaExceededCard from "@/features/chat/components/QuotaExceededCard"
import ChatErrorCard from "@/features/chat/components/ChatErrorCard"

interface ChatAreaProps {
  projectId: string
  chatId: string
  chatName: string
}

interface RadarState {
  itemId: string
  filename: string
  spots: BlindSpot[]
  loading: boolean
}

function TypingIndicatorBubble() {
  return (
    <div className="flex justify-start" aria-label="Assistant is typing">
      <div className="inline-flex items-center gap-1.5 rounded-2xl border border-border bg-surface px-4 py-3">
        <span className="size-2 animate-bounce rounded-full bg-teal [animation-delay:-0.3s]" />
        <span className="size-2 animate-bounce rounded-full bg-teal [animation-delay:-0.15s]" />
        <span className="size-2 animate-bounce rounded-full bg-teal" />
      </div>
    </div>
  )
}

function BlindSpotRadarCard({
  radar,
  onSelectQuestion,
  onDismiss,
}: {
  radar: RadarState
  onSelectQuestion: (question: string) => void
  onDismiss: () => void
}) {
  return (
    <div className="rounded-xl border border-teal/30 bg-[#141414] p-4 text-ink shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <Radar className="size-4 shrink-0 text-[#4ADE80]" />
          <p className="truncate font-display text-sm font-medium text-[#F3F4F6]">
            Blind Spot Radar · <span className="text-[#4ADE80]">{radar.filename}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss Blind Spot Radar"
          className="rounded p-1 text-muted-foreground transition-colors hover:bg-white/10 hover:text-[#F3F4F6]"
        >
          <X className="size-3.5" />
        </button>
      </div>

      {radar.loading ? (
        <p className="font-mono text-xs text-muted-foreground">
          Scanning document for conspicuously missing details…
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
          {radar.spots.map((spot, idx) => (
            <button
              key={`${radar.itemId}-${idx}`}
              type="button"
              onClick={() => onSelectQuestion(spot.suggested_question)}
              className="group flex flex-col items-start rounded-lg border border-border bg-[#0A0A0A] p-3 text-left transition-colors hover:border-[#4ADE80]/70 hover:bg-[#1A2E22]/40"
            >
              <span className="inline-flex items-center gap-1.5 font-mono text-[0.65rem] tracking-wide text-[#4ADE80] uppercase">
                <AlertTriangle className="size-3 shrink-0" />
                Missing #{idx + 1}
              </span>
              <p className="mt-1 text-xs font-semibold text-[#F3F4F6]">{spot.title}</p>
              <p className="mt-1 text-[0.72rem] leading-snug text-[#9CA3AF]">
                {spot.why_it_matters}
              </p>
              <p className="mt-2 font-mono text-[0.68rem] text-[#4ADE80] group-hover:underline">
                Ask: {spot.suggested_question}
              </p>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function ChatArea({ projectId, chatId, chatName }: ChatAreaProps) {
  const queryClient = useQueryClient()
  const queryKey = useMemo(() => ["messages", chatId], [chatId])
  const bottomRef = useRef<HTMLDivElement>(null)

  const { data: messages, isLoading } = useQuery({
    queryKey,
    queryFn: () => listMessages(chatId),
    staleTime: 60_000,
  })

  const chatStream = useChatStream()
  const [uploadStatus, setUploadStatus] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [radar, setRadar] = useState<RadarState | null>(null)

  const wasStreamingRef = useRef(false)
  useEffect(() => {
    if (wasStreamingRef.current && !chatStream.isStreaming && !chatStream.wasStopped) {
      queryClient.invalidateQueries({ queryKey })
    }
    wasStreamingRef.current = chatStream.isStreaming
  }, [chatStream.isStreaming, chatStream.wasStopped, queryClient, queryKey])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, chatStream.isStreaming, chatStream.partialAnswer, chatStream.error, radar])

  function handleSend(message: string, mode: RetrievalMode = "hybrid") {
    const optimisticMsg: Message = {
      id: `optimistic-${Date.now()}`,
      chat_id: chatId,
      role: "user",
      content: message,
      created_at: new Date().toISOString(),
    }
    queryClient.setQueryData<Message[]>(queryKey, (prev) => [...(prev ?? []), optimisticMsg])
    chatStream.send(chatId, message, mode)
  }

  async function waitAndFetchBlindSpots(collectionId: string, itemId: string, filename: string) {
    setRadar({ itemId, filename, spots: [], loading: true })
    // Poll briefly until background processing finishes saving the file
    for (let attempt = 0; attempt < 8; attempt++) {
      try {
        const items = await listCollectionItems(collectionId)
        queryClient.setQueryData(["collection-items", collectionId], items)
        const current = items.find((it) => it.id === itemId)
        if (current && current.status !== "processing") {
          break
        }
      } catch {
        break
      }
      await new Promise((r) => setTimeout(r, 1200))
    }

    try {
      const res = await generateItemBlindSpots(collectionId, itemId)
      if (res.blind_spots && res.blind_spots.length > 0) {
        setRadar({ itemId, filename, spots: res.blind_spots.slice(0, 3), loading: false })
      } else {
        setRadar(null)
      }
    } catch {
      setRadar(null)
    }
  }

  async function handleFileUpload(fileList: FileList) {
    const files = Array.from(fileList)
    if (files.length === 0) return

    setUploadError(null)
    setUploadStatus(
      files.length === 1 ? `Uploading ${files[0].name}…` : `Uploading ${files.length} files…`,
    )
    try {
      const collections = await queryClient.fetchQuery({
        queryKey: ["collections", projectId],
        queryFn: () => listCollections(projectId),
      })

      const chatColName = `chat:${chatId}`
      let target = collections.find((c) => c.name === chatColName)
      if (!target) {
        target = await createCollection(projectId, { name: chatColName })
      }

      const uploaded = await uploadCollectionFiles(target.id, files)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["collections", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["collection-items", target.id] }),
      ])
      setUploadStatus(null)

      // Trigger Zero-Prompt Blind Spot Radar on the first uploaded file
      if (uploaded && uploaded.length > 0) {
        const first = uploaded[0]
        void waitAndFetchBlindSpots(target.id, first.id, first.name)
      }
    } catch (err) {
      setUploadStatus(null)
      setUploadError(
        err instanceof ApiError
          ? err.message
          : "Upload failed. Check file format (PDF, TXT, CSV, XLSX).",
      )
    }
  }

  return (
    <div className="flex h-full flex-1 flex-col min-w-0">
      <div className="border-b border-border px-4 py-3">
        <p className="text-sm text-muted-foreground">
          Chat: <span className="font-medium text-ink">{chatName}</span>
        </p>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {isLoading && !messages && (
          <p className="text-sm text-muted-foreground">Loading messages...</p>
        )}

        {!isLoading && messages && messages.length === 0 && !chatStream.isStreaming && !radar && (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-muted-foreground">
            <MessageSquare className="size-6" />
            <p className="text-sm">No messages yet. Type below to start the conversation.</p>
          </div>
        )}

        {messages?.map((msg) => (
          <ChatMessageBubble
            key={msg.id}
            role={msg.role}
            content={msg.content}
            sources={msg.sources}
            sqlResult={msg.sql_result}
            verification={msg.verification}
            chatId={chatId}
            messageId={msg.id.startsWith("optimistic-") ? undefined : msg.id}
            projectId={projectId}
          />
        ))}

        {radar && (radar.loading || radar.spots.length > 0) && (
          <BlindSpotRadarCard
            radar={radar}
            onSelectQuestion={(q) => handleSend(q, "hybrid")}
            onDismiss={() => setRadar(null)}
          />
        )}

        {chatStream.isStreaming && <TypingIndicatorBubble />}

        {!chatStream.isStreaming && chatStream.wasStopped && chatStream.partialAnswer && (
          <ChatMessageBubble
            role="assistant"
            content={chatStream.partialAnswer}
            sources={chatStream.partialSources}
            sqlResult={chatStream.partialSqlResult}
            verification={chatStream.partialVerification}
            chatId={chatId}
            projectId={projectId}
          />
        )}

        {chatStream.error &&
          (chatStream.error.code === "quota_exceeded" ? (
            <QuotaExceededCard
              used={chatStream.error.used}
              limit={chatStream.error.limit}
              resetAt={chatStream.error.resetAt}
            />
          ) : (
            <ChatErrorCard message={chatStream.error.message} />
          ))}

        <div ref={bottomRef} />
      </div>

      <ChatInput
        disabled={chatStream.isStreaming}
        isStreaming={chatStream.isStreaming}
        uploadStatus={uploadStatus}
        uploadError={uploadError}
        onSend={handleSend}
        onStop={chatStream.stop}
        onFileSelected={handleFileUpload}
      />
    </div>
  )
}

export default ChatArea
