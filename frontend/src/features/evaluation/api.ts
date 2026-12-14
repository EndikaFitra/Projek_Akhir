import { request } from '@/api/client'
import type {
  EvaluationRunDetail,
  EvaluationRunOut,
  EvaluationRunType,
} from '@/features/evaluation/types'
import type { components } from '@/api/schema'

export type OnlineEvaluationAccepted = components['schemas']['OnlineEvaluationAccepted']

export interface EvaluationRunFilters {
  runType: EvaluationRunType | ''
  page: number
  size: number
}

export interface EvaluationRunPage {
  items: EvaluationRunOut[]
  total: number
  page: number
  size: number
}

export function listEvaluationRuns(filters: EvaluationRunFilters): Promise<EvaluationRunPage> {
  const params = new URLSearchParams()
  if (filters.runType) params.set('run_type', filters.runType)
  params.set('page', String(filters.page))
  params.set('size', String(filters.size))
  return request<EvaluationRunPage>(`/admin/evaluations?${params.toString()}`)
}

export function getEvaluationRun(runId: string): Promise<EvaluationRunDetail> {
  return request<EvaluationRunDetail>(`/admin/evaluations/${runId}`)
}

export function importEvaluationRun(runKey: string): Promise<EvaluationRunDetail> {
  return request<EvaluationRunDetail>('/admin/evaluations/import', {
    method: 'POST',
    body: { run_key: runKey },
  })
}

export function startOnlineEvaluation(sampleSize: number): Promise<OnlineEvaluationAccepted> {
  return request<OnlineEvaluationAccepted>('/admin/evaluations/online', {
    method: 'POST',
    body: { sample_size: sampleSize },
  })
}
