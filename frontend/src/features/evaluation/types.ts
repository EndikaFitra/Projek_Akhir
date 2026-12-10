import type { components } from '@/api/schema'

export type EvaluationRunOut = components['schemas']['EvaluationRunOut']
export type EvaluationRunDetail = components['schemas']['EvaluationRunDetail']
export type EvaluationResultOut = components['schemas']['EvaluationResultOut']
export type EvaluationRunType = 'offline' | 'online'
export type RunStatus = 'pending' | 'running' | 'completed' | 'failed'

export interface MetricDefinition {
  key: string
  label: string
  stage: 'Retrieval' | 'Generasi'
  aliases: readonly string[]
}

/** Six experiment metrics in the order used by `docs/EVALUATION.md` § 4. */
export const METRICS: readonly MetricDefinition[] = [
  {
    key: 'context_precision',
    label: 'Context Precision',
    stage: 'Retrieval',
    aliases: ['context_precision', 'llm_context_precision_with_reference'],
  },
  {
    key: 'context_recall',
    label: 'Context Recall',
    stage: 'Retrieval',
    aliases: ['context_recall', 'llm_context_recall'],
  },
  {
    key: 'faithfulness',
    label: 'Faithfulness',
    stage: 'Generasi',
    aliases: ['faithfulness'],
  },
  {
    key: 'answer_relevancy',
    label: 'Answer Relevancy',
    stage: 'Generasi',
    aliases: ['answer_relevancy', 'response_relevancy'],
  },
  {
    key: 'answer_correctness',
    label: 'Answer Correctness',
    stage: 'Generasi',
    aliases: ['answer_correctness'],
  },
  {
    key: 'answer_similarity',
    label: 'Semantic Similarity',
    stage: 'Generasi',
    aliases: ['answer_similarity', 'semantic_similarity'],
  },
]

const METHOD_ORDER = ['recursive', 'hierarchical', 'semantic'] as const

export interface ExtraScore {
  key: string
  label: string
  value: number
}

export interface MethodScoreRow {
  method: string
  scores: Record<string, number | null>
  extras: ExtraScore[]
  combined: number | null
}

export function isRunType(value: string): value is EvaluationRunType {
  return value === 'offline' || value === 'online'
}

export function runTypeLabel(value: string): string {
  if (value === 'offline') return 'Offline'
  if (value === 'online') return 'Online'
  return value
}

export function statusLabel(value: string): string {
  if (value === 'completed') return 'Selesai'
  if (value === 'running') return 'Berjalan'
  if (value === 'pending') return 'Menunggu'
  if (value === 'failed') return 'Gagal'
  return value
}

export function statusVariant(value: string): 'success' | 'default' | 'outline' | 'destructive' {
  if (value === 'completed') return 'success'
  if (value === 'running') return 'default'
  if (value === 'failed') return 'destructive'
  return 'outline'
}

function normalizeKey(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_')
}

function canonicalMetric(raw: string): string | null {
  const key = normalizeKey(raw)
  const metric = METRICS.find(
    (candidate) => candidate.key === key || candidate.aliases.includes(key),
  )
  return metric?.key ?? null
}

function asNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value.replace(',', '.'))
    return Number.isFinite(parsed) ? parsed : null
  }
  return null
}

function methodSortKey(method: string): [number, string] {
  const index = METHOD_ORDER.indexOf(method as (typeof METHOD_ORDER)[number])
  return [index === -1 ? METHOD_ORDER.length : index, method]
}

/** Normalize `summary` (`{method: {metric: score}}`) into rows per method. */
export function normalizeSummary(summary: Record<string, unknown> | null): MethodScoreRow[] {
  if (!summary) return []
  const rows: MethodScoreRow[] = []
  for (const [method, rawMetrics] of Object.entries(summary)) {
    if (!rawMetrics || typeof rawMetrics !== 'object' || Array.isArray(rawMetrics)) continue
    const scores: Record<string, number | null> = Object.fromEntries(
      METRICS.map((metric) => [metric.key, null]),
    )
    const extras = new Map<string, ExtraScore>()
    for (const [rawKey, rawValue] of Object.entries(rawMetrics as Record<string, unknown>)) {
      const value = asNumber(rawValue)
      if (value === null) continue
      const key = canonicalMetric(rawKey)
      if (key) {
        scores[key] = value
      } else {
        extras.set(normalizeKey(rawKey), {
          key: normalizeKey(rawKey),
          label: rawKey,
          value,
        })
      }
    }
    const available = METRICS.map((metric) => scores[metric.key]).filter(
      (value): value is number => value !== null,
    )
    rows.push({
      method,
      scores,
      extras: [...extras.values()],
      combined: available.length
        ? Math.round(
            (available.reduce((sum, value) => sum + value, 0) / available.length) * 10_000,
          ) / 10_000
        : null,
    })
  }
  return rows.sort((left, right) => {
    const [leftIndex, leftMethod] = methodSortKey(left.method)
    const [rightIndex, rightMethod] = methodSortKey(right.method)
    return leftIndex - rightIndex || leftMethod.localeCompare(rightMethod)
  })
}

/** Highest value in a metric column, or `null` when no method has a score. */
export function bestScore(rows: MethodScoreRow[], metricKey: string): number | null {
  const values = rows
    .map((row) => row.scores[metricKey])
    .filter((value): value is number => value !== null && value !== undefined)
  return values.length ? Math.max(...values) : null
}

export function bestCombined(rows: MethodScoreRow[]): number | null {
  const values = rows.map((row) => row.combined).filter((value): value is number => value !== null)
  return values.length ? Math.max(...values) : null
}

/** Union of extra metric keys across methods, keeping a stable label per key. */
export function extraMetricKeys(rows: MethodScoreRow[]): ExtraScore[] {
  const seen = new Map<string, ExtraScore>()
  for (const row of rows) {
    for (const extra of row.extras) {
      if (!seen.has(extra.key)) seen.set(extra.key, extra)
    }
  }
  return [...seen.values()]
}

export function formatScore(value: number | null): string {
  return value === null ? '—' : value.toFixed(3)
}

export function isActiveStatus(status: string): boolean {
  return status === 'pending' || status === 'running'
}
