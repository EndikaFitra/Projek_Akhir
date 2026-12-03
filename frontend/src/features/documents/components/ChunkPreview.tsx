import { useState } from 'react'
import { ChevronDown, ChevronUp } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Pagination } from '@/features/documents/components/Pagination'
import { useDocumentChunks } from '@/features/documents/hooks'
import type { ChunkingMethod, DocumentChunk } from '@/features/documents/types'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 10

function locationLabel(chunk: DocumentChunk): string | null {
  const parts = [chunk.bab, chunk.pasal, chunk.ayat].filter(Boolean)
  return parts.length > 0 ? parts.join(' › ') : chunk.heading_path
}

function ChunkCard({ chunk }: { chunk: DocumentChunk }) {
  const [expanded, setExpanded] = useState(false)
  const location = locationLabel(chunk)

  return (
    <li className="space-y-2 border-b p-3 last:border-0">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-muted-foreground">#{chunk.index}</span>
        <Badge variant="outline">{chunk.method}</Badge>
        <span className="text-xs text-muted-foreground">{chunk.n_tokens} token</span>
      </div>
      {location && <p className="text-xs font-medium text-muted-foreground">{location}</p>}
      <p
        className={cn(
          'text-sm whitespace-pre-wrap text-foreground/90',
          !expanded && 'line-clamp-4',
        )}
      >
        {chunk.text}
      </p>
      <Button
        type="button"
        variant="ghost"
        size="xs"
        onClick={() => setExpanded((current) => !current)}
        aria-expanded={expanded}
        aria-label={expanded ? `Ringkas chunk ${chunk.index}` : `Tampilkan chunk ${chunk.index}`}
      >
        {expanded ? (
          <ChevronUp className="size-3" aria-hidden="true" />
        ) : (
          <ChevronDown className="size-3" aria-hidden="true" />
        )}
        {expanded ? 'Ringkas' : 'Tampilkan penuh'}
      </Button>
    </li>
  )
}

interface ChunkPreviewProps {
  documentId: string
  method: ChunkingMethod
}

export function ChunkPreview({ documentId, method }: ChunkPreviewProps) {
  const [page, setPage] = useState(1)
  const chunks = useDocumentChunks(documentId, { method, page, size: PAGE_SIZE })

  if (chunks.isPending) {
    return <p className="p-4 text-sm text-muted-foreground">Memuat chunk…</p>
  }

  if (chunks.isError) {
    return (
      <div className="space-y-2 p-4">
        <p className="text-sm text-destructive">Chunk tidak dapat dimuat.</p>
        <Button variant="outline" size="sm" onClick={() => void chunks.refetch()}>
          Coba lagi
        </Button>
      </div>
    )
  }

  const items = chunks.data?.items ?? []

  return (
    <div>
      {items.length === 0 ? (
        <p className="p-4 text-sm text-muted-foreground">
          Belum ada chunk untuk metode {method}. Jalankan proses ulang bila dokumen belum terindeks.
        </p>
      ) : (
        <ul className="divide-y">
          {items.map((chunk) => (
            <ChunkCard key={chunk.id} chunk={chunk} />
          ))}
        </ul>
      )}
      <Pagination
        page={page}
        size={PAGE_SIZE}
        total={chunks.data?.total ?? 0}
        onPageChange={setPage}
        label="chunk"
      />
    </div>
  )
}
