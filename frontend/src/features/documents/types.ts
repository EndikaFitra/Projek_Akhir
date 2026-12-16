import type { components } from '@/api/schema'

export type DocumentOut = components['schemas']['DocumentOut']
export type DocumentDetail = components['schemas']['DocumentDetail']
export type DocumentAccepted = components['schemas']['DocumentAccepted']
export type IngestionJob = components['schemas']['IngestionJobOut']
export type DocumentChunk = components['schemas']['ChunkOut']
export type DocumentPage = components['schemas']['Page_DocumentOut_']
export type ChunkPage = components['schemas']['Page_ChunkOut_']
export type ChunkingMethod = components['schemas']['ChunkMethod']
export type DocumentStatus = components['schemas']['DocumentStatus']

export const CHUNKING_METHODS: ReadonlyArray<{ value: ChunkingMethod; label: string }> = [
  { value: 'hierarchical', label: 'Hierarchical' },
  { value: 'recursive', label: 'Recursive' },
  { value: 'semantic', label: 'Semantic' },
]

export const DOCUMENT_STATUSES: ReadonlyArray<{ value: DocumentStatus; label: string }> = [
  { value: 'uploaded', label: 'Diunggah' },
  { value: 'parsing', label: 'Parsing' },
  { value: 'chunking', label: 'Chunking' },
  { value: 'indexing', label: 'Indexing' },
  { value: 'ready', label: 'Siap' },
  { value: 'failed', label: 'Gagal' },
]

const FINAL_JOB_STATUSES = new Set(['completed', 'failed'])

export function isFinalJob(status: string | undefined): boolean {
  return status !== undefined && FINAL_JOB_STATUSES.has(status)
}

export function statusLabel(status: string): string {
  return DOCUMENT_STATUSES.find((entry) => entry.value === status)?.label ?? status
}

export function statusIsBusy(status: string): boolean {
  return (
    status === 'uploaded' || status === 'parsing' || status === 'chunking' || status === 'indexing'
  )
}

/** Normalize a stored method string to the API enum (defaults to hierarchical). */
export function asChunkingMethod(value: string | null | undefined): ChunkingMethod {
  return value === 'recursive' || value === 'semantic' ? value : 'hierarchical'
}
