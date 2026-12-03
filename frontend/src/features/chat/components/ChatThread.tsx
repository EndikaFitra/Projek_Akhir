import { useEffect, useRef, useState, type ReactNode } from 'react'

import { CitationDialog } from '@/features/chat/components/CitationDialog'
import { MessageBubble } from '@/features/chat/components/MessageBubble'
import type { ChatMessage, Citation } from '@/features/chat/types'

interface ChatThreadProps {
  messages: ChatMessage[]
  streaming: boolean
  feedbackBusyId: string | null
  onFeedback: (messageId: string, rating: 1 | -1) => void
  children?: ReactNode
}

/** Scrollable message log with auto-stick-to-bottom and one shared citation dialog. */
export function ChatThread({
  messages,
  streaming,
  feedbackBusyId,
  onFeedback,
  children,
}: ChatThreadProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const stickRef = useRef(true)
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container || !stickRef.current) return
    container.scrollTop = container.scrollHeight
  }, [messages])

  const handleScroll = () => {
    const container = containerRef.current
    if (!container) return
    const distance = container.scrollHeight - container.scrollTop - container.clientHeight
    stickRef.current = distance < 120
  }

  return (
    <>
      <div
        ref={containerRef}
        onScroll={handleScroll}
        className="min-h-0 flex-1 overflow-y-auto"
        aria-busy={streaming}
      >
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6 sm:px-6">
          {messages.length === 0 ? children : null}
          {messages.map((message) => (
            <MessageBubble
              key={message.id}
              message={message}
              onCitationClick={setActiveCitation}
              onFeedback={onFeedback}
              feedbackBusy={feedbackBusyId === message.id}
            />
          ))}
        </div>
      </div>
      <CitationDialog citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </>
  )
}
