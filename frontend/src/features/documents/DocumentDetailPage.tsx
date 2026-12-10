import { useCallback, useState } from 'react'
import { ArrowLeft, FileUp, RefreshCw } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { NativeSelect } from '@/components/ui/native-select'
import { useToast } from '@/components/ToastProvider'
import { ChunkPreview } from '@/features/documents/components/ChunkPreview'
import { DocumentMetaCard } from '@/features/documents/components/DocumentMetaCard'
import { JobBanner } from '@/features/documents/components/JobBanner'
import { JobSummaryCard } from '@/features/documents/components/JobSummaryCard'
import { ReindexDialog } from '@/features/documents/components/ReindexDialog'
import { ReplaceFileDialog } from '@/features/documents/components/ReplaceFileDialog'
import { useDocument } from '@/features/documents/hooks'
import { asChunkingMethod, CHUNKING_METHODS, type ChunkingMethod } from '@/features/documents/types'

export default function DocumentDetailPage() {
  const { documentId } = useParams<{ documentId: string }>()
  const queryClient = useQueryClient()
  const { show } = useToast()
  const documentQuery = useDocument(documentId)
  const [methodOverride, setMethodOverride] = useState<ChunkingMethod | null>(null)
  const [reindexOpen, setReindexOpen] = useState(false)
  const [replaceOpen, setReplaceOpen] = useState(false)
  const [job, setJob] = useState<{ id: string; label: string } | null>(null)

  const document = documentQuery.data

  const handleAccepted = useCallback(
    (accepted: { document: { title: string }; job_id: string }, title: string) => {
      setJob({ id: accepted.job_id, label: accepted.document.title })
      show({ title, description: 'Ingestion berjalan di latar belakang.' })
      void queryClient.invalidateQueries({ queryKey: ['admin', 'documents'] })
      void queryClient.invalidateQueries({ queryKey: ['admin', 'document', documentId] })
    },
    [documentId, queryClient, show],
  )

  const handleJobSettled = useCallback(
    (status: 'completed' | 'failed') => {
      void queryClient.invalidateQueries({ queryKey: ['admin', 'documents'] })
      void queryClient.invalidateQueries({ queryKey: ['admin', 'document'] })
      show({
        title: status === 'completed' ? 'Ingestion selesai' : 'Ingestion gagal',
        description:
          status === 'completed'
            ? 'Chunk dan vektor dokumen sudah diperbarui.'
            : 'Lihat pesan galat pada kartu job terakhir.',
        variant: status === 'completed' ? 'default' : 'destructive',
      })
    },
    [queryClient, show],
  )

  if (documentQuery.isPending) {
    return <p className="text-sm text-muted-foreground">Memuat dokumen…</p>
  }

  if (documentQuery.isError || !document) {
    const notFound = documentQuery.error instanceof ApiError && documentQuery.error.status === 404
    return (
      <section className="space-y-3">
        <Button variant="ghost" size="sm" asChild>
          <Link to="/admin/documents">
            <ArrowLeft className="size-4" aria-hidden="true" />
            Kembali ke dokumen
          </Link>
        </Button>
        <Card>
          <CardContent className="space-y-2 pt-6">
            <p className="text-sm font-medium">
              {notFound ? 'Dokumen tidak ditemukan.' : 'Dokumen tidak dapat dimuat.'}
            </p>
            {!notFound && (
              <Button variant="outline" size="sm" onClick={() => void documentQuery.refetch()}>
                Coba lagi
              </Button>
            )}
          </CardContent>
        </Card>
      </section>
    )
  }

  const method = methodOverride ?? asChunkingMethod(document.chunking_method)

  return (
    <section className="space-y-4">
      <Button variant="ghost" size="sm" asChild className="-ml-2">
        <Link to="/admin/documents">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Kembali ke dokumen
        </Link>
      </Button>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-heading text-2xl font-semibold tracking-tight">{document.title}</h1>
          <p className="truncate font-mono text-xs text-muted-foreground">{document.doc_key}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => setReindexOpen(true)}>
            <RefreshCw className="size-4" aria-hidden="true" />
            Proses ulang
          </Button>
          <Button variant="outline" size="sm" onClick={() => setReplaceOpen(true)}>
            <FileUp className="size-4" aria-hidden="true" />
            Ganti file
          </Button>
        </div>
      </div>

      {job && (
        <JobBanner
          key={job.id}
          jobId={job.id}
          label={job.label}
          onSettled={handleJobSettled}
          onDismiss={() => setJob(null)}
        />
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <DocumentMetaCard document={document} />
        <JobSummaryCard job={document.last_job ?? null} />
      </div>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-base">Pratinjau chunk</CardTitle>
          <NativeSelect
            aria-label="Metode chunk"
            className="w-44"
            value={method}
            onChange={(event) => setMethodOverride(event.target.value as ChunkingMethod)}
          >
            {CHUNKING_METHODS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </NativeSelect>
        </CardHeader>
        <CardContent className="p-0">
          <ChunkPreview key={method} documentId={document.id} method={method} />
        </CardContent>
      </Card>

      {reindexOpen && (
        <ReindexDialog
          document={document}
          onClose={() => setReindexOpen(false)}
          onAccepted={(accepted) => handleAccepted(accepted, 'Proses ulang dimulai')}
        />
      )}

      {replaceOpen && (
        <ReplaceFileDialog
          document={document}
          onClose={() => setReplaceOpen(false)}
          onAccepted={(accepted) => handleAccepted(accepted, 'File diganti, reindex dimulai')}
        />
      )}
    </section>
  )
}
