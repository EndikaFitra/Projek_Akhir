import { ChevronDown, Timer } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { useElapsedMs } from '@/features/chat/hooks/useElapsedMs'
import { buildLatencyBreakdown, formatLatency, type MessageLatency } from '@/lib/latency'
import { cn } from '@/lib/utils'

interface StreamingLatencyIndicatorProps {
  startedAt?: number
  elapsedMs?: number
  phase: 'processing' | 'generating'
}

export function StreamingLatencyIndicator({
  startedAt,
  elapsedMs,
  phase,
}: StreamingLatencyIndicatorProps) {
  const internalElapsed = useElapsedMs(elapsedMs === undefined, startedAt)
  const elapsed = elapsedMs ?? internalElapsed
  const isProcessing = phase === 'processing'

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-xs text-muted-foreground',
        isProcessing && 'py-0.5',
      )}
    >
      <Timer
        className={cn('size-3.5 shrink-0', isProcessing && 'animate-pulse text-primary')}
        aria-hidden="true"
      />
      <span role="status">{isProcessing ? 'Memproses…' : 'Menyusun jawaban…'}</span>
      <span className="tabular-nums" aria-hidden="true">
        {formatLatency(elapsed)}
      </span>
    </span>
  )
}

interface LatencyBadgeProps {
  latency: MessageLatency
  rewrittenQuery?: string | null
  open: boolean
  onToggle: () => void
  panelId: string
}

export function LatencyBadge({
  latency,
  rewrittenQuery,
  open,
  onToggle,
  panelId,
}: LatencyBadgeProps) {
  const breakdown = buildLatencyBreakdown(latency, rewrittenQuery)
  const formatted = formatLatency(latency.total)

  if (breakdown.length === 0) {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 text-xs text-muted-foreground tabular-nums">
        <Timer className="size-3.5 shrink-0" aria-hidden="true" />
        <span>{formatted}</span>
      </span>
    )
  }

  return (
    <Button
      variant="ghost"
      size="sm"
      type="button"
      className="h-7 gap-1 px-2 text-xs font-normal text-muted-foreground tabular-nums"
      aria-expanded={open}
      aria-controls={panelId}
      aria-label={`Waktu proses ${formatted}`}
      onClick={onToggle}
    >
      <Timer className="size-3.5 shrink-0" aria-hidden="true" />
      <span>{formatted}</span>
      <ChevronDown
        className={cn('size-3 shrink-0 transition-transform', open && 'rotate-180')}
        aria-hidden="true"
      />
    </Button>
  )
}

interface LatencyBreakdownPanelProps {
  id: string
  latency: MessageLatency
  rewrittenQuery?: string | null
}

export function LatencyBreakdownPanel({ id, latency, rewrittenQuery }: LatencyBreakdownPanelProps) {
  const breakdown = buildLatencyBreakdown(latency, rewrittenQuery)
  if (breakdown.length === 0) return null

  return (
    <div id={id} className="w-full max-w-xs rounded-lg border bg-muted/40 px-3 py-2 text-xs">
      <dl className="space-y-1">
        {breakdown.map((item) => {
          const isTotal = item.key === 'total'
          return (
            <div
              key={item.key}
              className={cn(
                'flex items-center justify-between gap-4',
                isTotal
                  ? 'border-t border-border/60 pt-1 font-medium text-foreground'
                  : 'text-muted-foreground',
              )}
            >
              <dt>{item.label}</dt>
              <dd className="tabular-nums">{formatLatency(item.ms)}</dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}
