import { fetchEventSource, type EventSourceMessage } from '@microsoft/fetch-event-source'

import {
  ApiError,
  apiUrl,
  ensureAccessToken,
  notifyUnauthorized,
  readApiError,
  refreshSession,
  request,
} from '@/api/client'
import type { Citation, FeedbackOut, SessionDetail, SessionOut, SessionPage } from './types'

export function listSessions(page = 1, size = 50): Promise<SessionPage> {
  return request<SessionPage>(`/chat/sessions?page=${page}&size=${size}`)
}

export function createSession(title?: string): Promise<SessionOut> {
  return request<SessionOut>('/chat/sessions', {
    method: 'POST',
    body: title ? { title } : {},
  })
}

export function getSession(sessionId: string): Promise<SessionDetail> {
  return request<SessionDetail>(`/chat/sessions/${sessionId}`)
}

export function renameSession(sessionId: string, title: string): Promise<SessionOut> {
  return request<SessionOut>(`/chat/sessions/${sessionId}`, {
    method: 'PATCH',
    body: { title },
  })
}

export function deleteSession(sessionId: string): Promise<void> {
  return request<void>(`/chat/sessions/${sessionId}`, { method: 'DELETE' })
}

export function sendFeedback(
  messageId: string,
  rating: 1 | -1,
  comment?: string,
): Promise<FeedbackOut> {
  return request<FeedbackOut>(`/chat/messages/${messageId}/feedback`, {
    method: 'POST',
    body: comment ? { rating, comment } : { rating },
  })
}

export interface StreamCallbacks {
  onStart?: (messageId: string) => void
  onToken?: (delta: string) => void
  onCitations?: (citations: Citation[]) => void
  onDone?: (payload: { messageId: string | null; latencyMs: unknown }) => void
  onError?: (error: { code: string; message: string }) => void
}

/** Internal signal: the access token was refreshed, replay the same POST once. */
class RetryAfterRefresh extends Error {}

function asString(value: unknown): string | null {
  return typeof value === 'string' ? value : null
}

function parseData(event: EventSourceMessage): Record<string, unknown> {
  try {
    const parsed: unknown = JSON.parse(event.data)
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>) : {}
  } catch {
    return {}
  }
}

function handleEvent(event: EventSourceMessage, callbacks: StreamCallbacks): void {
  const data = parseData(event)
  switch (event.event) {
    case 'start': {
      const messageId = asString(data.message_id)
      if (messageId) callbacks.onStart?.(messageId)
      break
    }
    case 'token': {
      const delta = data.delta
      if (typeof delta === 'string' && delta.length > 0) callbacks.onToken?.(delta)
      break
    }
    case 'citations':
      callbacks.onCitations?.(Array.isArray(data.citations) ? (data.citations as Citation[]) : [])
      break
    case 'done':
      callbacks.onDone?.({
        messageId: asString(data.message_id),
        latencyMs: data.latency_ms ?? null,
      })
      break
    case 'error':
      callbacks.onError?.({
        code: typeof data.code === 'string' ? data.code : 'LLM_ERROR',
        message:
          typeof data.message === 'string' && data.message.length > 0
            ? data.message
            : 'Terjadi kesalahan saat menyusun jawaban.',
      })
      break
    default:
      break
  }
}

/**
 * POST a question and consume the SSE answer.
 *
 * A 401 on `onopen` refreshes the token once and replays the request exactly once; when
 * the refresh fails the session is cleared and the request is rejected with `ApiError`.
 * Aborting `signal` resolves normally so callers can keep the partial answer.
 */
export async function streamMessage(
  sessionId: string,
  content: string,
  signal: AbortSignal,
  callbacks: StreamCallbacks,
): Promise<void> {
  const url = apiUrl(`/chat/sessions/${sessionId}/messages`)

  for (let attempt = 0; attempt < 2; attempt += 1) {
    let retrying = false
    const token = await ensureAccessToken()
    try {
      await fetchEventSource(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ content }),
        signal,
        openWhenHidden: true,
        fetch: (input, init) => fetch(input, init),
        async onopen(response) {
          if (response.status === 401 && attempt === 0) {
            const session = await refreshSession()
            retrying = true
            if (!session) throw new ApiError(401, 'UNAUTHORIZED', 'Sesi telah berakhir')
            throw new RetryAfterRefresh()
          }
          if (!response.ok) throw await readApiError(response)
        },
        onmessage(event) {
          handleEvent(event, callbacks)
        },
        onerror(error) {
          throw error
        },
      })
      return
    } catch (error) {
      if (signal.aborted) return
      if (retrying && error instanceof RetryAfterRefresh) continue
      if (error instanceof ApiError && error.status === 401) notifyUnauthorized()
      throw error
    }
  }
}
