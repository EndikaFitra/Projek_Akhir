import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate, useParams } from 'react-router'
import { LoaderCircle } from 'lucide-react'

import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/button'
import { useToast } from '@/components/ToastProvider'
import { ChatInput, MAX_QUESTION_LENGTH } from '@/features/chat/components/ChatInput'
import { ChatThread } from '@/features/chat/components/ChatThread'
import { EmptyState } from '@/features/chat/components/EmptyState'
import { useChatStream } from '@/features/chat/hooks/useChatStream'
import { createSession, getSession, sendFeedback } from '@/features/chat/api'
import { sessionTitle } from '@/features/chat/format'
import { toChatMessages, type ChatMessage, type SessionDetail } from '@/features/chat/types'

function localId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.'
}

export default function ChatPage() {
  const { sessionId } = useParams<{ sessionId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { show } = useToast()
  const { streaming, start, stop } = useChatStream()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [feedbackBusyId, setFeedbackBusyId] = useState<string | null>(null)
  const loadedSession = useRef<string | null>(null)

  const sessionQuery = useQuery({
    queryKey: ['chat', 'session', sessionId],
    queryFn: () => getSession(sessionId as string),
    enabled: Boolean(sessionId),
  })

  useEffect(() => {
    if (!sessionId) {
      loadedSession.current = null
      setMessages([])
      return
    }
    if (!sessionQuery.data) return
    if (loadedSession.current === sessionId) return
    loadedSession.current = sessionId
    setMessages(toChatMessages(sessionQuery.data.messages ?? []))
  }, [sessionId, sessionQuery.data])

  useEffect(() => {
    const error = sessionQuery.error
    if (error instanceof ApiError && error.status === 404) {
      loadedSession.current = null
      show({
        title: 'Percakapan tidak ditemukan',
        description: 'Sesi mungkin sudah dihapus.',
        variant: 'destructive',
      })
      void navigate('/chat', { replace: true })
    }
  }, [sessionQuery.error, navigate, show])

  const handleSend = useCallback(
    async (raw: string) => {
      const content = raw.trim()
      if (!content || content.length > MAX_QUESTION_LENGTH || streaming) return
      setDraft('')

      let targetId = sessionId ?? null
      if (!targetId) {
        try {
          const created = await createSession()
          targetId = created.id
          loadedSession.current = created.id
          queryClient.setQueryData<SessionDetail>(['chat', 'session', created.id], {
            ...created,
            messages: [],
          })
          void navigate(`/chat/${created.id}`, { replace: true })
          void queryClient.invalidateQueries({ queryKey: ['chat', 'sessions'] })
        } catch (error) {
          show({
            title: 'Gagal memulai percakapan',
            description: errorMessage(error),
            variant: 'destructive',
          })
          return
        }
      }

      const activeSessionId = targetId
      const localAssistantId = `local-assistant-${localId()}`
      const now = new Date().toISOString()
      setMessages((current) => [
        ...current,
        {
          id: `local-user-${localId()}`,
          role: 'user',
          content,
          status: 'complete',
          citations: [],
          feedback: null,
          created_at: now,
        },
        {
          id: localAssistantId,
          role: 'assistant',
          content: '',
          status: 'streaming',
          citations: [],
          feedback: null,
          created_at: now,
        },
      ])

      let assistantId = localAssistantId
      let settled = false
      const patchAssistant = (patch: (message: ChatMessage) => ChatMessage) => {
        setMessages((current) =>
          current.map((message) => (message.id === assistantId ? patch(message) : message)),
        )
      }

      try {
        const result = await start(activeSessionId, content, {
          onStart: (messageId) => {
            if (!messageId) return
            assistantId = messageId
            setMessages((current) =>
              current.map((message) =>
                message.id === localAssistantId ? { ...message, id: messageId } : message,
              ),
            )
          },
          onToken: (delta) =>
            patchAssistant((message) => ({ ...message, content: message.content + delta })),
          onCitations: (citations) => patchAssistant((message) => ({ ...message, citations })),
          onDone: () => {
            settled = true
            patchAssistant((message) => ({ ...message, status: 'complete' }))
          },
          onError: (error) => {
            settled = true
            patchAssistant((message) => ({
              ...message,
              status: 'error',
              error: error.message,
            }))
            show({
              title: 'Jawaban gagal dibuat',
              description: error.message,
              variant: 'destructive',
            })
          },
        })

        if (result.aborted) {
          settled = true
          patchAssistant((message) => ({ ...message, status: 'stopped' }))
        } else if (!settled) {
          patchAssistant((message) => ({
            ...message,
            status: 'error',
            error: 'Koneksi terputus sebelum jawaban selesai.',
          }))
        }
      } catch (error) {
        patchAssistant((message) => ({
          ...message,
          status: 'error',
          error: errorMessage(error),
        }))
        show({
          title: 'Gagal mengirim pertanyaan',
          description: errorMessage(error),
          variant: 'destructive',
        })
      } finally {
        void queryClient.invalidateQueries({ queryKey: ['chat', 'sessions'] })
        void queryClient.invalidateQueries({ queryKey: ['chat', 'session', activeSessionId] })
      }
    },
    [sessionId, streaming, queryClient, navigate, show, start],
  )

  const handleFeedback = useCallback(
    async (messageId: string, rating: 1 | -1) => {
      setFeedbackBusyId(messageId)
      try {
        const feedback = await sendFeedback(messageId, rating)
        setMessages((current) =>
          current.map((message) => (message.id === messageId ? { ...message, feedback } : message)),
        )
      } catch (error) {
        show({
          title: 'Gagal menyimpan penilaian',
          description: errorMessage(error),
          variant: 'destructive',
        })
      } finally {
        setFeedbackBusyId(null)
      }
    },
    [show],
  )

  const notFound = sessionQuery.error instanceof ApiError && sessionQuery.error.status === 404
  const heading = sessionQuery.data
    ? sessionTitle(sessionQuery.data)
    : sessionId
      ? 'Percakapan'
      : 'Percakapan baru'

  return (
    <section className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-3 border-b px-4 py-3 sm:px-6">
        <div className="min-w-0">
          <h1 className="truncate font-heading text-base font-semibold">{heading}</h1>
          <p className="text-xs text-muted-foreground">
            Jawaban disertai sitasi dari dokumen resmi PENS.
          </p>
        </div>
      </div>

      {sessionQuery.isPending && sessionId ? (
        <div
          className="flex flex-1 items-center justify-center gap-2 text-sm text-muted-foreground"
          role="status"
        >
          <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
          Memuat percakapan…
        </div>
      ) : sessionQuery.isError && !notFound ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 px-6 text-center">
          <p className="text-sm text-muted-foreground">Percakapan gagal dimuat.</p>
          <Button variant="outline" onClick={() => void sessionQuery.refetch()}>
            Coba lagi
          </Button>
        </div>
      ) : (
        <ChatThread
          messages={messages}
          streaming={streaming}
          feedbackBusyId={feedbackBusyId}
          onFeedback={(messageId, rating) => void handleFeedback(messageId, rating)}
        >
          <EmptyState onExample={(question) => void handleSend(question)} disabled={streaming} />
        </ChatThread>
      )}

      <ChatInput
        value={draft}
        onChange={setDraft}
        onSend={() => void handleSend(draft)}
        onStop={stop}
        streaming={streaming}
        disabled={Boolean(sessionId) && sessionQuery.isPending}
      />
    </section>
  )
}
