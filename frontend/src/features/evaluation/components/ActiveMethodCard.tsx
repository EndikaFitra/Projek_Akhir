import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { LoaderCircle } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '@/api/client'
import {
  getActiveChunkingMethod,
  updateActiveChunkingMethod,
  type ChunkingMethod,
} from '@/api/admin'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { NativeSelect } from '@/components/ui/native-select'
import { useToast } from '@/components/ToastProvider'
import { methodLabel } from '@/features/documents/format'

const METHODS: ReadonlyArray<{ value: ChunkingMethod; label: string }> = [
  { value: 'recursive', label: 'Recursive' },
  { value: 'hierarchical', label: 'Hierarchical' },
  { value: 'semantic', label: 'Semantic' },
]

/** Shows and updates the chunking method used by the live chatbot. */
export function ActiveMethodCard() {
  const queryClient = useQueryClient()
  const { show } = useToast()
  const [pending, setPending] = useState<ChunkingMethod | null>(null)

  const settingsQuery = useQuery({
    queryKey: ['admin', 'settings'],
    queryFn: getActiveChunkingMethod,
    staleTime: 60_000,
  })

  const mutation = useMutation({
    mutationFn: (method: ChunkingMethod) => updateActiveChunkingMethod(method),
    onSuccess: (data) => {
      queryClient.setQueryData(['admin', 'settings'], data)
      void queryClient.invalidateQueries({ queryKey: ['admin', 'documents'] })
      show({
        title: 'Metode chunking diperbarui',
        description: `Chatbot kini memakai ${methodLabel(data.active_chunking_method)}.`,
      })
      setPending(null)
    },
    onError: (error) => {
      show({
        title: 'Gagal mengubah metode chunking',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
      setPending(null)
    },
  })

  const current = settingsQuery.data?.active_chunking_method
  const available = settingsQuery.data?.available_methods ?? []

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Metode chunking aktif
          {current && <Badge variant="secondary">{methodLabel(current)}</Badge>}
        </CardTitle>
        <CardDescription>
          Hanya metode yang sudah diimpor ke database yang dapat dipilih. Metode lain ditandai
          &ldquo;belum diindeks&rdquo;.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {settingsQuery.isError ? (
          <p className="text-sm text-destructive">
            Pengaturan tidak dapat dimuat.{' '}
            <button
              type="button"
              className="underline"
              onClick={() => void settingsQuery.refetch()}
            >
              Coba lagi
            </button>
          </p>
        ) : settingsQuery.isPending ? (
          <div className="h-9 w-full animate-pulse rounded-md bg-muted" aria-hidden="true" />
        ) : (
          <div className="space-y-2">
            <div className="flex items-center gap-3">
              <NativeSelect
                aria-label="Metode chunking aktif"
                value={current}
                disabled={mutation.isPending}
                onChange={(event) => {
                  const method = event.target.value as ChunkingMethod
                  if (method !== current) setPending(method)
                }}
              >
                {METHODS.map((entry) => {
                  const indexed = available.includes(entry.value)
                  return (
                    <option key={entry.value} value={entry.value} disabled={!indexed}>
                      {indexed ? entry.label : `${entry.label} (belum diindeks)`}
                    </option>
                  )
                })}
              </NativeSelect>
              {mutation.isPending && (
                <span className="flex items-center gap-1 text-xs text-muted-foreground">
                  <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
                  Menyimpan…
                </span>
              )}
            </div>
            {current && !available.includes(current) && (
              <p className="text-xs text-destructive">
                {methodLabel(current)} belum memiliki indeks untuk dokumen aktif. Impor korpus untuk
                metode ini atau pilih metode lain.
              </p>
            )}
          </div>
        )}
      </CardContent>

      {pending && (
        <ConfirmDialog
          title="Ganti metode chunking aktif?"
          description={
            <>
              Chatbot akan memakai{' '}
              <span className="font-medium text-foreground">{methodLabel(pending)}</span> untuk
              semua pertanyaan baru. Koleksi retrieval lain tidak dihapus.
            </>
          }
          confirmLabel="Ganti metode"
          busy={mutation.isPending}
          onConfirm={() => mutation.mutate(pending)}
          onClose={() => setPending(null)}
        />
      )}
    </Card>
  )
}
