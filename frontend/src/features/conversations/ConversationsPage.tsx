import { useState } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { useDebouncedValue } from '@/lib/useDebouncedValue'
import { getActiveChunkingMethod } from '@/api/admin'
import { useQuery } from '@tanstack/react-query'
import { Badge } from '@/components/ui/badge'
import {
  ConversationFilters,
  type ConversationFilterValues,
} from '@/features/conversations/components/ConversationFilters'
import { ConversationDrawer } from '@/features/conversations/components/ConversationDrawer'
import { ConversationsTable } from '@/features/conversations/components/ConversationsTable'
import { useConversations } from '@/features/conversations/hooks'
import { methodLabel } from '@/features/documents/format'

const PAGE_SIZE = 20

const EMPTY_FILTERS: ConversationFilterValues = {
  user: '',
  dateFrom: '',
  dateTo: '',
  rating: '',
}

export default function ConversationsPage() {
  const [filters, setFilters] = useState<ConversationFilterValues>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const debouncedUser = useDebouncedValue(filters.user)

  const conversationsQuery = useConversations({
    user: debouncedUser,
    dateFrom: filters.dateFrom,
    dateTo: filters.dateTo,
    rating: filters.rating,
    page,
    size: PAGE_SIZE,
  })
  const settingsQuery = useQuery({
    queryKey: ['admin', 'settings'],
    queryFn: getActiveChunkingMethod,
    staleTime: 5 * 60_000,
  })

  const isFiltered = Object.values(filters).some((value) => value !== '')

  const updateFilters = (patch: Partial<ConversationFilterValues>) => {
    setFilters((current) => ({ ...current, ...patch }))
    setPage(1)
  }

  const messages = conversationsQuery.data?.items ?? []

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Log Percakapan</h1>
          <p className="text-sm text-muted-foreground">
            Telusuri pertanyaan, jawaban, rating, dan konteks retrieval.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">
            Metode aktif: {methodLabel(settingsQuery.data?.active_chunking_method ?? null)}
          </Badge>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void conversationsQuery.refetch()}
            disabled={conversationsQuery.isFetching}
            aria-label="Muat ulang log percakapan"
          >
            <RefreshCw
              className={conversationsQuery.isFetching ? 'size-4 animate-spin' : 'size-4'}
              aria-hidden="true"
            />
            Muat ulang
          </Button>
        </div>
      </div>

      <ConversationFilters
        values={filters}
        onChange={updateFilters}
        onReset={() => {
          setFilters(EMPTY_FILTERS)
          setPage(1)
        }}
        isFiltered={isFiltered}
      />

      {conversationsQuery.isError ? (
        <Card>
          <CardContent className="flex flex-col items-start gap-3 pt-6">
            <p className="flex items-center gap-2 text-sm text-destructive">
              <AlertTriangle className="size-4" aria-hidden="true" />
              Log percakapan tidak dapat dimuat.
            </p>
            <p className="text-sm text-muted-foreground">
              {conversationsQuery.error instanceof ApiError
                ? conversationsQuery.error.message
                : 'Tidak dapat menghubungi server.'}
            </p>
            <Button variant="outline" size="sm" onClick={() => void conversationsQuery.refetch()}>
              Coba lagi
            </Button>
          </CardContent>
        </Card>
      ) : conversationsQuery.isPending ? (
        <div className="rounded-lg border bg-card px-4 py-10 text-center text-sm text-muted-foreground">
          Memuat pesan…
        </div>
      ) : (
        <ConversationsTable
          messages={messages}
          total={conversationsQuery.data?.total ?? 0}
          page={page}
          size={PAGE_SIZE}
          onPageChange={setPage}
          onOpen={(message) => setSelectedId(message.id)}
        />
      )}

      {selectedId && (
        <ConversationDrawer messageId={selectedId} onClose={() => setSelectedId(null)} />
      )}
    </section>
  )
}
