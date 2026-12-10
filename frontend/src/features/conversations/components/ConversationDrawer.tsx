import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { formatDateTime, methodLabel } from '@/features/documents/format'
import { conversationRoleLabel, latencyTotal } from '@/features/conversations/format'
import { useConversationDetail } from '@/features/conversations/hooks'
import type { ConversationContext } from '@/features/conversations/types'
import { buildLatencyBreakdown, formatLatency, parseLatency } from '@/lib/latency'

function ContextCard({ context }: { context: ConversationContext }) {
  return (
    <li className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-muted-foreground">Peringkat {context.rank}</span>
        <Badge variant="outline" className="font-mono">
          {context.chunk_id}
        </Badge>
      </div>
      <dl className="grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-muted-foreground">Dense</dt>
          <dd className="font-medium tabular-nums">{context.dense_rank ?? '—'}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">BM25</dt>
          <dd className="font-medium tabular-nums">{context.bm25_rank ?? '—'}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">RRF</dt>
          <dd className="font-medium tabular-nums">{context.rrf_score.toFixed(4)}</dd>
        </div>
      </dl>
      <p className="line-clamp-4 text-sm whitespace-pre-wrap text-foreground/90">
        {context.text_snapshot}
      </p>
      <details className="text-xs">
        <summary className="cursor-pointer text-muted-foreground">Lihat teks chunk</summary>
        <p className="mt-2 text-sm whitespace-pre-wrap">{context.text_snapshot}</p>
      </details>
    </li>
  )
}

interface ConversationDrawerProps {
  messageId: string
  onClose: () => void
}

/** Right-side drawer with the stored question, answer and retrieval log. */
export function ConversationDrawer({ messageId, onClose }: ConversationDrawerProps) {
  const detailQuery = useConversationDetail(messageId)
  const detail = detailQuery.data
  const latency = detail ? latencyTotal(detail.message.latency_ms) : null
  const parsedLatency = detail ? parseLatency(detail.message.latency_ms) : null
  const latencyBreakdown = parsedLatency
    ? buildLatencyBreakdown(parsedLatency, detail?.message.rewritten_query).filter(
        (item) => item.key !== 'total',
      )
    : []

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="top-0 right-0 left-auto h-dvh max-h-dvh w-full max-w-2xl translate-x-0 translate-y-0 grid-rows-[auto_1fr] gap-0 overflow-hidden rounded-none border-y-0 border-r-0 p-0 sm:max-w-2xl">
        <DialogHeader className="border-b p-4 pr-12">
          <DialogTitle>Detail percakapan</DialogTitle>
          <DialogDescription>
            {detail
              ? `${formatDateTime(detail.message.created_at)} · ${detail.message.user_email}`
              : 'Memuat detail pesan…'}
          </DialogDescription>
        </DialogHeader>

        <div className="min-h-0 space-y-5 overflow-y-auto p-4">
          {detailQuery.isError ? (
            <div className="space-y-2">
              <p className="text-sm text-destructive">Detail percakapan tidak dapat dimuat.</p>
              <Button variant="outline" size="sm" onClick={() => void detailQuery.refetch()}>
                Coba lagi
              </Button>
            </div>
          ) : !detail ? (
            <p className="text-sm text-muted-foreground">Memuat detail…</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={detail.message.role === 'assistant' ? 'secondary' : 'outline'}>
                  {conversationRoleLabel(detail.message.role)}
                </Badge>
                {detail.message.chunking_method && (
                  <Badge variant="outline">{methodLabel(detail.message.chunking_method)}</Badge>
                )}
                {detail.message.model && <Badge variant="outline">{detail.message.model}</Badge>}
                <Badge variant="outline">
                  {latency === null ? 'Latensi —' : `Latensi ${latency} ms`}
                </Badge>
                {detail.message.rating !== null && (
                  <Badge variant={detail.message.rating === 1 ? 'success' : 'destructive'}>
                    {detail.message.rating === 1 ? '👍 Positif' : '👎 Negatif'}
                  </Badge>
                )}
              </div>

              {latencyBreakdown.length > 0 && (
                <dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                  {latencyBreakdown.map((item) => (
                    <div key={item.key} className="flex items-center gap-1.5">
                      <dt>{item.label}</dt>
                      <dd className="font-medium text-foreground tabular-nums">
                        {formatLatency(item.ms)}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}

              <section className="space-y-1.5">
                <h3 className="text-sm font-semibold">Pertanyaan</h3>
                <p className="text-sm whitespace-pre-wrap">{detail.question || '—'}</p>
                {detail.message.rewritten_query &&
                  detail.message.rewritten_query !== detail.question && (
                    <p className="text-xs text-muted-foreground">
                      Query yang ditulis ulang: {detail.message.rewritten_query}
                    </p>
                  )}
              </section>

              <section className="space-y-1.5">
                <h3 className="text-sm font-semibold">Jawaban</h3>
                <p className="text-sm whitespace-pre-wrap">
                  {detail.answer ?? 'Belum ada jawaban tersimpan.'}
                </p>
              </section>

              <section className="space-y-2">
                <h3 className="text-sm font-semibold">
                  Konteks terambil ({detail.contexts.length})
                </h3>
                {detail.contexts.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    Tidak ada konteks retrieval yang tersimpan untuk pesan ini.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {detail.contexts.map((context) => (
                      <ContextCard key={`${context.rank}-${context.chunk_id}`} context={context} />
                    ))}
                  </ul>
                )}
              </section>
            </>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
