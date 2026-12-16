import { useEffect, useRef, type KeyboardEvent } from 'react'
import { ArrowUp, Square } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export const MAX_QUESTION_LENGTH = 1000

interface ChatInputProps {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  onStop: () => void
  streaming: boolean
  disabled?: boolean
}

export function ChatInput({
  value,
  onChange,
  onSend,
  onStop,
  streaming,
  disabled = false,
}: ChatInputProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 160)}px`
  }, [value])

  const canSend = value.trim().length > 0 && !streaming && !disabled

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      if (canSend) onSend()
    }
  }

  return (
    <div className="border-t bg-background/95 backdrop-blur">
      <div className="mx-auto w-full max-w-3xl px-4 py-3 sm:px-6">
        <div className="flex items-end gap-2 rounded-xl border bg-card p-2 shadow-sm focus-within:ring-2 focus-within:ring-ring/40">
          <textarea
            ref={textareaRef}
            value={value}
            rows={1}
            maxLength={MAX_QUESTION_LENGTH}
            disabled={disabled}
            placeholder="Tulis pertanyaan tentang peraturan akademik…"
            aria-label="Pertanyaan"
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={handleKeyDown}
            className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-1 py-1.5 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-60"
          />
          {streaming ? (
            <Button
              type="button"
              size="icon"
              variant="outline"
              onClick={onStop}
              aria-label="Hentikan jawaban"
            >
              <Square className="size-3.5 fill-current" aria-hidden="true" />
            </Button>
          ) : (
            <Button
              type="button"
              size="icon"
              onClick={onSend}
              disabled={!canSend}
              aria-label="Kirim pertanyaan"
            >
              <ArrowUp className="size-4" aria-hidden="true" />
            </Button>
          )}
        </div>
        <div className="mt-1.5 flex items-center justify-between gap-2 px-1 text-[0.7rem] text-muted-foreground">
          <span className="hidden sm:inline">Enter untuk kirim · Shift+Enter baris baru</span>
          <span
            className={cn(
              'ml-auto tabular-nums',
              value.length > MAX_QUESTION_LENGTH - 100 && 'text-destructive',
            )}
          >
            {value.length}/{MAX_QUESTION_LENGTH}
          </span>
        </div>
      </div>
    </div>
  )
}
