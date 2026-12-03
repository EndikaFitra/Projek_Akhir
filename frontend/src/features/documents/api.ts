import { request } from '@/api/client'
import type {
  ChunkPage,
  ChunkingMethod,
  DocumentAccepted,
  DocumentDetail,
  DocumentPage,
  DocumentStatus,
  IngestionJob,
} from '@/features/documents/types'

export interface DocumentFilters {
  q?: string
  status?: DocumentStatus | ''
  category?: string
  method?: ChunkingMethod | ''
  page: number
  size: number
}

function queryString(filters: DocumentFilters): string {
  const params = new URLSearchParams()
  if (filters.q) params.set('q', filters.q)
  if (filters.status) params.set('status', filters.status)
  if (filters.category) params.set('category', filters.category)
  if (filters.method) params.set('method', filters.method)
  params.set('page', String(filters.page))
  params.set('size', String(filters.size))
  return params.toString()
}

export function listDocuments(filters: DocumentFilters): Promise<DocumentPage> {
  return request<DocumentPage>(`/admin/documents?${queryString(filters)}`)
}

export interface UploadDocumentInput {
  file: File
  title?: string
  category?: string
  year?: number
  chunkingMethod?: ChunkingMethod
}

export function uploadDocument(input: UploadDocumentInput): Promise<DocumentAccepted> {
  const form = new FormData()
  form.append('file', input.file)
  if (input.title) form.append('title', input.title)
  if (input.category) form.append('category', input.category)
  if (input.year !== undefined) form.append('year', String(input.year))
  if (input.chunkingMethod) form.append('chunking_method', input.chunkingMethod)
  return request<DocumentAccepted>('/admin/documents', { method: 'POST', body: form })
}

export function getDocument(documentId: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/admin/documents/${documentId}`)
}

export function replaceDocumentFile(documentId: string, file: File): Promise<DocumentAccepted> {
  const form = new FormData()
  form.append('file', file)
  return request<DocumentAccepted>(`/admin/documents/${documentId}/file`, {
    method: 'PUT',
    body: form,
  })
}

export interface DocumentPatch {
  title?: string
  category?: string
  year?: number
  is_active?: boolean
}

export function updateDocument(documentId: string, patch: DocumentPatch): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/admin/documents/${documentId}`, {
    method: 'PATCH',
    body: patch,
  })
}

export function deleteDocument(documentId: string): Promise<void> {
  return request<void>(`/admin/documents/${documentId}`, { method: 'DELETE' })
}

export function reindexDocument(
  documentId: string,
  method?: ChunkingMethod,
): Promise<DocumentAccepted> {
  return request<DocumentAccepted>(`/admin/documents/${documentId}/reindex`, {
    method: 'POST',
    body: method ? { chunking_method: method } : {},
  })
}

export interface ChunkFilters {
  method?: ChunkingMethod | ''
  page: number
  size: number
}

export function listChunks(documentId: string, filters: ChunkFilters): Promise<ChunkPage> {
  const params = new URLSearchParams()
  if (filters.method) params.set('method', filters.method)
  params.set('page', String(filters.page))
  params.set('size', String(filters.size))
  return request<ChunkPage>(`/admin/documents/${documentId}/chunks?${params.toString()}`)
}

export function getJob(jobId: string): Promise<IngestionJob> {
  return request<IngestionJob>(`/admin/jobs/${jobId}`)
}

export interface ChunkingSettings {
  active_chunking_method: ChunkingMethod
}

export function getActiveChunkingMethod(): Promise<ChunkingSettings> {
  return request<ChunkingSettings>('/admin/settings')
}
