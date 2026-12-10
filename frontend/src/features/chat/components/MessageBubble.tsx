import { useId, useState } from 'react'
import { Bot, Check, CircleAlert, Copy, ThumbsDown, ThumbsUp, User } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { CitationPanel } from '@/features/chat/components/CitationPanel'
import {
  LatencyBadge,
  LatencyBreakdownPanel,
  StreamingLatencyIndicator,
} from '@/features/chat/components/LatencyIndicator'
import { useElapsedMs } from '@/features/chat/hooks/useElapsedMs'
import { MarkdownAnswer } from '@/features/chat/components/MarkdownAnswer'
import type { ChatMessage, Citation } from '@/features/chat/types'

interface MessageBubbleProps {
  message: ChatMessage
  onCitationClick: (citation: Citation) => void
  onFeedback: (messageId: string, rating: 1 | -1) => void
  feedbackBusy: boolean
}

export function MessageBubble({
  message,
  onCitationClick,
  onFeedback,
  feedbackBusy,
}: MessageBubbleProps) {
  const [copied, setCopied] = useState(false)
  const [latencyOpen, setLatencyOpen] = useState(false)
  const latencyPanelId = useId()
  const isUser = message.role === 'user'
  const streamingElapsed = useElapsedMs(
    !isUser && message.status === 'streaming',
    message.started_at,
  )
  const isLocal = message.id.startsWith('local-')
  const canReact = !isUser && !isLocal && message.status === 'complete'
  const rating = message.feedback?.rating

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // Clipboard access can be blocked; leave the button in its idle state.
    }
  }

  if (isUser) {
    return (
      <div className="flex justify-end gap-2">
        <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground sm:max-w-[75%]">
          {message.content}
        </div>
        <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-muted">
          <User className="size-4 text-muted-foreground" aria-hidden="true" />
        </div>
      </div>
    )
  }

  return (
    <div className="flex gap-2">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/10">
        <Bot className="size-4 text-primary" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        <div
          className={cn(
            'rounded-2xl rounded-tl-sm border bg-card px-4 py-3 shadow-sm',
            message.status === 'error' && 'border-destructive/40 bg-destructive/5',
          )}
        >
          {message.content.length > 0 ? (
            <MarkdownAnswer
              content={message.content}
              citations={message.citations}
              onCitationClick={onCitationClick}
            />
          ) : message.status === 'streaming' ? (
            <StreamingLatencyIndicator elapsedMs={streamingElapsed} phase="processing" />
          ) : null}

          {message.status === 'streaming' && message.content.length > 0 && (
            <span
              className="ml-0.5 inline-block h-4 w-1 animate-pulse rounded-full bg-primary align-text-bottom"
              aria-hidden="true"
            />
          )}

          {message.status === 'error' && (
            <p
              className={cn(
                'flex items-start gap-2 text-xs text-destructive',
                message.content.length > 0 && 'mt-3 border-t border-destructive/20 pt-2',
              )}
              role="alert"
            >
              <CircleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
              <span>{message.error ?? 'Jawaban gagal diselesaikan. Silakan ajukan ulang.'}</span>
            </p>
          )}

          {message.status === 'stopped' && (
            <Badge variant="outline" className="mt-2">
              Jawaban dihentikan
            </Badge>
          )}
        </div>

        {message.status === 'streaming' && message.content.length > 0 && (
          <StreamingLatencyIndicator elapsedMs={streamingElapsed} phase="generating" />
        )}

        <CitationPanel citations={message.citations} onCitationClick={onCitationClick} />

        {canReact && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-1">
              <Button
                variant={rating === 1 ? 'secondary' : 'ghost'}
                size="icon-sm"
                aria-label="Jawaban membantu"
                aria-pressed={rating === 1}
                disabled={feedbackBusy}
                onClick={() => onFeedback(message.id, 1)}
              >
                <ThumbsUp className="size-3.5" aria-hidden="true" />
              </Button>
              <Button
                variant={rating === -1 ? 'secondary' : 'ghost'}
                size="icon-sm"
                aria-label="Jawaban kurang membantu"
                aria-pressed={rating === -1}
                disabled={feedbackBusy}
                onClick={() => onFeedback(message.id, -1)}
              >
                <ThumbsDown className="size-3.5" aria-hidden="true" />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Salin jawaban"
                onClick={() => void handleCopy()}
              >
                {copied ? (
                  <Check className="size-3.5 text-emerald-600" aria-hidden="true" />
                ) : (
                  <Copy className="size-3.5" aria-hidden="true" />
                )}
              </Button>
              {message.latency_ms && (
                <>
                  <span className="px-1 text-xs text-muted-foreground/60" aria-hidden="true">
                    ·
                  </span>
                  <LatencyBadge
                    latency={message.latency_ms}
                    rewrittenQuery={message.rewritten_query}
                    open={latencyOpen}
                    onToggle={() => setLatencyOpen((prev) => !prev)}
                    panelId={latencyPanelId}
                  />
                </>
              )}
            </div>
            {latencyOpen && message.latency_ms && (
              <LatencyBreakdownPanel
                id={latencyPanelId}
                latency={message.latency_ms}
                rewrittenQuery={message.rewritten_query}
              />
            )}
          </div>
        )}
      </div>
    </div>
  )
}
