import { useCallback, useState } from 'react'
import { AlertTriangle, Plus, RefreshCw } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'

import { ApiError } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { useToast } from '@/components/ToastProvider'
import { useDebouncedValue } from '@/lib/useDebouncedValue'
import { deleteDocument, updateDocument } from '@/features/documents/api'
import {
  DocumentsFilters,
  type DocumentFilterValues,
} from '@/features/documents/components/DocumentsFilters'
import { DocumentsTable } from '@/features/documents/components/DocumentsTable'
import { JobBanner } from '@/features/documents/components/JobBanner'
import { ReindexDialog } from '@/features/documents/components/ReindexDialog'
import { ReplaceFileDialog } from '@/features/documents/components/ReplaceFileDialog'
import { UploadDialog } from '@/features/documents/components/UploadDialog'
import { useActiveChunkingMethod, useDocuments } from '@/features/documents/hooks'
import { methodLabel } from '@/features/documents/format'
import type { DocumentAccepted, DocumentOut } from '@/features/documents/types'

const PAGE_SIZE = 20

const EMPTY_FILTERS: DocumentFilterValues = { q: '', status: '', category: '', method: '' }

export default function DocumentsPage() {
  const queryClient = useQueryClient()
  const { show } = useToast()
  const [filters, setFilters] = useState<DocumentFilterValues>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [job, setJob] = useState<{ id: string; label: string } | null>(null)
  const [reindexTarget, setReindexTarget] = useState<DocumentOut | null>(null)
  const [replaceTarget, setReplaceTarget] = useState<DocumentOut | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<DocumentOut | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [togglingId, setTogglingId] = useState<string | null>(null)

  const debouncedQ = useDebouncedValue(filters.q)
  const debouncedCategory = useDebouncedValue(filters.category)

  const documentsQuery = useDocuments({
    q: debouncedQ,
    status: filters.status,
    category: debouncedCategory,
    method: filters.method,
    page,
    size: PAGE_SIZE,
  })
  const activeSettings = useActiveChunkingMethod()
  const activeMethod = activeSettings.data?.active_chunking_method ?? 'hierarchical'

  const isFiltered = Object.values(filters).some((value) => value !== '')

  const updateFilters = (patch: Partial<DocumentFilterValues>) => {
    setFilters((current) => ({ ...current, ...patch }))
    setPage(1)
  }

  const invalidateDocuments = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ['admin', 'documents'] })
    void queryClient.invalidateQueries({ queryKey: ['admin', 'document'] })
  }, [queryClient])

  const handleAccepted = useCallback(
    (accepted: DocumentAccepted, title: string) => {
      setJob({ id: accepted.job_id, label: accepted.document.title })
      show({ title, description: 'Ingestion berjalan di latar belakang.' })
      invalidateDocuments()
    },
    [invalidateDocuments, show],
  )

  const handleJobSettled = useCallback(
    (status: 'completed' | 'failed') => {
      invalidateDocuments()
      if (status === 'completed') {
        show({ title: 'Ingestion selesai', description: 'Dokumen siap dipakai chatbot.' })
      } else {
        show({
          title: 'Ingestion gagal',
          description: 'Buka detail dokumen untuk melihat pesan galat.',
          variant: 'destructive',
        })
      }
    },
    [invalidateDocuments, show],
  )

  const handleToggleActive = async (document: DocumentOut, isActive: boolean) => {
    setTogglingId(document.id)
    try {
      await updateDocument(document.id, { is_active: isActive })
      invalidateDocuments()
    } catch (error) {
      show({
        title: 'Gagal mengubah status aktif',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    } finally {
      setTogglingId(null)
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await deleteDocument(deleteTarget.id)
      show({ title: 'Dokumen dihapus', description: deleteTarget.title })
      setDeleteTarget(null)
      if (documentsQuery.data?.items.length === 1 && page > 1) setPage(page - 1)
      invalidateDocuments()
    } catch (error) {
      show({
        title: 'Gagal menghapus dokumen',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    } finally {
      setDeleting(false)
    }
  }

  const documents = documentsQuery.data?.items ?? []

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Dokumen</h1>
          <p className="text-sm text-muted-foreground">
            Kelola sumber pengetahuan dan pantau proses ingestion.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">Metode aktif: {methodLabel(activeMethod)}</Badge>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void documentsQuery.refetch()}
            disabled={documentsQuery.isFetching}
            aria-label="Muat ulang daftar dokumen"
          >
            <RefreshCw
              className={documentsQuery.isFetching ? 'size-4 animate-spin' : 'size-4'}
              aria-hidden="true"
            />
            Muat ulang
          </Button>
          <Button size="sm" onClick={() => setUploadOpen(true)}>
            <Plus className="size-4" aria-hidden="true" />
            Unggah dokumen
          </Button>
        </div>
      </div>

      <DocumentsFilters
        values={filters}
        onChange={updateFilters}
        onReset={() => {
          setFilters(EMPTY_FILTERS)
          setPage(1)
        }}
        isFiltered={isFiltered}
      />

      {job && (
        <JobBanner
          key={job.id}
          jobId={job.id}
          label={job.label}
          onSettled={handleJobSettled}
          onDismiss={() => setJob(null)}
        />
      )}

      {documentsQuery.isError ? (
        <Card>
          <CardContent className="flex flex-col items-start gap-3 pt-6">
            <p className="flex items-center gap-2 text-sm text-destructive">
              <AlertTriangle className="size-4" aria-hidden="true" />
              Daftar dokumen tidak dapat dimuat.
            </p>
            <p className="text-sm text-muted-foreground">
              {documentsQuery.error instanceof ApiError
                ? documentsQuery.error.message
                : 'Tidak dapat menghubungi server.'}
            </p>
            <Button variant="outline" size="sm" onClick={() => void documentsQuery.refetch()}>
              Coba lagi
            </Button>
          </CardContent>
        </Card>
      ) : documentsQuery.isPending ? (
        <div className="rounded-lg border bg-card px-4 py-10 text-center text-sm text-muted-foreground">
          Memuat dokumen…
        </div>
      ) : (
        <DocumentsTable
          documents={documents}
          total={documentsQuery.data?.total ?? 0}
          page={page}
          size={PAGE_SIZE}
          togglingId={togglingId}
          onPageChange={setPage}
          onToggleActive={(document, isActive) => void handleToggleActive(document, isActive)}
          onReindex={setReindexTarget}
          onReplaceFile={setReplaceTarget}
          onDelete={setDeleteTarget}
        />
      )}

      {uploadOpen && (
        <UploadDialog
          activeMethod={activeMethod}
          onClose={() => setUploadOpen(false)}
          onAccepted={(accepted) => handleAccepted(accepted, 'Dokumen diunggah')}
        />
      )}

      {reindexTarget && (
        <ReindexDialog
          document={reindexTarget}
          onClose={() => setReindexTarget(null)}
          onAccepted={(accepted) => handleAccepted(accepted, 'Proses ulang dimulai')}
        />
      )}

      {replaceTarget && (
        <ReplaceFileDialog
          document={replaceTarget}
          onClose={() => setReplaceTarget(null)}
          onAccepted={(accepted) => handleAccepted(accepted, 'File diganti, reindex dimulai')}
        />
      )}

      {deleteTarget && (
        <ConfirmDialog
          title="Hapus dokumen?"
          description={
            <>
              <span className="font-medium text-foreground">{deleteTarget.title}</span> beserta
              seluruh chunk dan vektornya akan dihapus permanen. Tindakan ini tidak dapat
              dibatalkan.
            </>
          }
          confirmLabel="Hapus dokumen"
          destructive
          busy={deleting}
          onConfirm={() => void confirmDelete()}
          onClose={() => setDeleteTarget(null)}
        />
      )}
    </section>
  )
}
