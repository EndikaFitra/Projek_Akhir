export interface MessageLatency {
  total: number
  retrieval?: number
  generation?: number
}

export type LatencyStageKey = 'rewrite' | 'retrieval' | 'generation' | 'total'

export interface LatencyBreakdownItem {
  key: LatencyStageKey
  label: string
  ms: number
}

const tenthsFormatter = new Intl.NumberFormat('id-ID', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

const MIN_REWRITE_RESIDUAL_MS = 50

function nonNegativeFinite(value: unknown): number | undefined {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : undefined
}

/** Narrow an unknown server/SSE `latency_ms` payload into valid non-negative numbers. */
export function parseLatency(raw: unknown): MessageLatency | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const record = raw as Record<string, unknown>
  const total = nonNegativeFinite(record.total)
  if (total === undefined) return null

  const retrieval = nonNegativeFinite(record.retrieval)
  const generation = nonNegativeFinite(record.generation)
  return {
    total,
    ...(retrieval !== undefined ? { retrieval } : {}),
    ...(generation !== undefined ? { generation } : {}),
  }
}

/** Format milliseconds into concise Indonesian duration (`210 ms`, `3,7 dtk`, `1 mnt 4,2 dtk`). */
export function formatLatency(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return '0 ms'

  const roundedMs = Math.round(ms)
  if (roundedMs < 1000) return `${roundedMs} ms`

  const totalTenths = Math.round(ms / 100)
  if (totalTenths < 600) {
    return `${tenthsFormatter.format(totalTenths / 10)} dtk`
  }

  const minutes = Math.floor(totalTenths / 600)
  const remTenths = totalTenths % 600
  return `${minutes} mnt ${tenthsFormatter.format(remTenths / 10)} dtk`
}

/** Build ordered stage rows for display; empty when no stage breakdown exists beyond `total`. */
export function buildLatencyBreakdown(
  latency: MessageLatency,
  rewrittenQuery?: string | null,
): LatencyBreakdownItem[] {
  const { retrieval, generation, total } = latency
  if (retrieval === undefined && generation === undefined) return []

  const items: LatencyBreakdownItem[] = []
  if (rewrittenQuery?.trim() && retrieval !== undefined && generation !== undefined) {
    const residual = total - retrieval - generation
    if (residual >= MIN_REWRITE_RESIDUAL_MS) {
      items.push({ key: 'rewrite', label: 'Penulisan ulang query', ms: residual })
    }
  }
  if (retrieval !== undefined) {
    items.push({ key: 'retrieval', label: 'Pencarian dokumen', ms: retrieval })
  }
  if (generation !== undefined) {
    items.push({ key: 'generation', label: 'Penyusunan jawaban', ms: generation })
  }
  items.push({ key: 'total', label: 'Total', ms: total })
  return items
}
