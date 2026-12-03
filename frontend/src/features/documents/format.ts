const dateTime = new Intl.DateTimeFormat('id-ID', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const value = new Date(iso)
  return Number.isNaN(value.getTime()) ? '—' : dateTime.format(value)
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

const METHOD_LABELS: Record<string, string> = {
  recursive: 'Recursive',
  hierarchical: 'Hierarchical',
  semantic: 'Semantic',
}

export function methodLabel(method: string | null | undefined): string {
  if (!method) return '—'
  return METHOD_LABELS[method] ?? method
}

const SOURCE_TYPE_LABELS: Record<string, string> = {
  corpus_md: 'Korpus Markdown',
  upload_pdf: 'PDF unggahan',
  upload_md: 'Markdown unggahan',
}

export function sourceTypeLabel(sourceType: string): string {
  return SOURCE_TYPE_LABELS[sourceType] ?? sourceType
}

const JOB_STAGE_LABELS: Record<string, string> = {
  queued: 'Menunggu antrean',
  parse: 'Mengekstrak teks',
  normalize: 'Normalisasi',
  chunk: 'Memotong chunk',
  embed: 'Membuat embedding',
  db: 'Menyimpan chunk',
  bm25: 'Membangun indeks BM25',
  ready: 'Selesai',
}

export function jobStageLabel(stage: string | null | undefined): string {
  if (!stage) return '—'
  return JOB_STAGE_LABELS[stage] ?? stage
}
