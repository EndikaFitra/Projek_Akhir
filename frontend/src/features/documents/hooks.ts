import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { getActiveChunkingMethod } from '@/api/admin'
import {
  getDocument,
  getJob,
  listChunks,
  listDocuments,
  type ChunkFilters,
  type DocumentFilters,
} from '@/features/documents/api'
import { isFinalJob, statusIsBusy } from '@/features/documents/types'

const BUSY_POLL_MS = 3000

export function useDocuments(filters: DocumentFilters) {
  return useQuery({
    queryKey: ['admin', 'documents', filters],
    queryFn: () => listDocuments(filters),
    placeholderData: keepPreviousData,
    // Keep the table fresh while any row is still being ingested.
    refetchInterval: (query) =>
      query.state.data?.items.some((document) => statusIsBusy(document.status))
        ? BUSY_POLL_MS
        : false,
  })
}

export function useDocument(documentId: string | undefined) {
  return useQuery({
    queryKey: ['admin', 'document', documentId],
    queryFn: () => getDocument(documentId as string),
    enabled: Boolean(documentId),
    refetchInterval: (query) =>
      query.state.data && statusIsBusy(query.state.data.status) ? 2000 : false,
  })
}

export function useDocumentChunks(
  documentId: string | undefined,
  filters: ChunkFilters,
  enabled = true,
) {
  return useQuery({
    queryKey: ['admin', 'document', documentId, 'chunks', filters],
    queryFn: () => listChunks(documentId as string, filters),
    enabled: Boolean(documentId) && enabled,
    placeholderData: keepPreviousData,
  })
}

export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: ['admin', 'job', jobId],
    queryFn: () => getJob(jobId as string),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      if (query.state.status === 'error') return false
      if (isFinalJob(query.state.data?.status)) return false
      return 2000
    },
  })
}

export function useActiveChunkingMethod() {
  return useQuery({
    queryKey: ['admin', 'settings'],
    queryFn: getActiveChunkingMethod,
    staleTime: 5 * 60_000,
  })
}
