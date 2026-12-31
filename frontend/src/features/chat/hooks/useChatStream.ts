import { useCallback, useEffect, useRef, useState } from "react"

import {
  streamChatMessage,
  type RetrievalMode,
  type Source,
  type SqlResult,
  type VerificationReport,
} from "@/features/chat/api"
import { ApiError } from "@/shared/lib/apiClient"

export interface ChatStreamError {
  message: string
  code?: string
  used?: number
  limit?: number
  resetAt?: string
}

interface UseChatStreamResult {
  isStreaming: boolean
  wasStopped: boolean
  partialAnswer: string
  partialSources: Source[]
  partialSqlResult: SqlResult | null
  partialVerification: VerificationReport | null
  error: ChatStreamError | null
  send: (chatId: string, message: string, retrievalMode?: RetrievalMode) => void
  stop: () => void
  clearError: () => void
}

export function useChatStream(): UseChatStreamResult {
  const [isStreaming, setIsStreaming] = useState(false)
  const [wasStopped, setWasStopped] = useState(false)
  const [partialAnswer, setPartialAnswer] = useState("")
  const [partialSources, setPartialSources] = useState<Source[]>([])
  const [partialSqlResult, setPartialSqlResult] = useState<SqlResult | null>(null)
  const [partialVerification, setPartialVerification] = useState<VerificationReport | null>(null)
  const [error, setError] = useState<ChatStreamError | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => abortRef.current?.abort()
  }, [])

  const stop = useCallback(() => {
    if (abortRef.current) {
      setWasStopped(true)
      abortRef.current.abort()
      abortRef.current = null
      setIsStreaming(false)
    }
  }, [])

  const send = useCallback(
    (chatId: string, message: string, retrievalMode: RetrievalMode = "hybrid") => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller

      setError(null)
      setWasStopped(false)
      setPartialAnswer("")
      setPartialSources([])
      setPartialSqlResult(null)
      setPartialVerification(null)
      setIsStreaming(true)

      ;(async () => {
        try {
          for await (const event of streamChatMessage(
            chatId,
            message,
            retrievalMode,
            controller.signal,
          )) {
            if (event.type === "done") {
              setPartialAnswer(event.answer)
              setPartialSources(event.sources ?? [])
              setPartialSqlResult(event.sql_result ?? null)
              setPartialVerification(event.verification ?? null)
            } else if (event.type === "error") {
              setError({
                message: event.detail,
                code: event.code,
                used: event.used,
                limit: event.limit,
                resetAt: event.reset_at,
              })
            }
          }
        } catch (err) {
          if (err instanceof DOMException && err.name === "AbortError") {
            return
          }
          setError({
            message: err instanceof ApiError ? err.message : "Something went wrong.",
          })
        } finally {
          if (abortRef.current === controller) {
            abortRef.current = null
          }
          setIsStreaming(false)
        }
      })()
    },
    [],
  )

  return {
    isStreaming,
    wasStopped,
    partialAnswer,
    partialSources,
    partialSqlResult,
    partialVerification,
    error,
    send,
    stop,
    clearError: () => setError(null),
  }
}
