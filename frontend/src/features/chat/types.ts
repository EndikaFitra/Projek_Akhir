import type { components } from '@/api/schema'

export type SessionOut = components['schemas']['SessionOut']
export type SessionDetail = components['schemas']['SessionDetail']
export type SessionPage = components['schemas']['Page_SessionOut_']
export type FeedbackOut = components['schemas']['FeedbackOut']
export type ServerMessage = components['schemas']['MessageDetail']

/** Citation payload as defined by docs/RAG_PIPELINE.md § 9. */
export interface Citation {
  n: number
  chunk_id: string
  doc_id: string
  title: string | null
  bab: string | null
  pasal: string | null
  ayat: string | null
  snippet: string
}

export type MessageStatus = 'streaming' | 'complete' | 'error' | 'stopped'

export interface ChatMessage {
  id: string
  role: string
  content: string
  status: MessageStatus
  citations: Citation[]
  feedback: FeedbackOut | null
  created_at: string
  /** Client-side failure message for streams that ended without a `done` event. */
  error?: string
}

export function mapServerStatus(status: string): MessageStatus {
  if (status === 'complete' || status === 'error' || status === 'streaming') return status
  return 'complete'
}

export function toChatMessages(messages: ServerMessage[]): ChatMessage[] {
  return messages.map((message) => ({
    id: message.id,
    role: message.role,
    content: message.content,
    // A freshly loaded row cannot still be streaming; an interrupted turn is shown as stopped.
    status: message.status === 'streaming' ? 'stopped' : mapServerStatus(message.status),
    citations: (message.citations ?? []) as unknown as Citation[],
    feedback: message.feedback ?? null,
    created_at: message.created_at,
    error:
      message.status === 'error'
        ? 'Jawaban ini gagal diselesaikan. Silakan ajukan ulang.'
        : undefined,
  }))
}
