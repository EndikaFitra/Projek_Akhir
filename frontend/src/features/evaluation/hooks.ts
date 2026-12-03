import { keepPreviousData, useQuery } from '@tanstack/react-query'

import {
  getEvaluationRun,
  listEvaluationRuns,
  type EvaluationRunFilters,
} from '@/features/evaluation/api'
import { isActiveStatus } from '@/features/evaluation/types'

const ACTIVE_POLL_MS = 3000

export function useEvaluationRuns(filters: EvaluationRunFilters) {
  return useQuery({
    queryKey: ['admin', 'evaluations', filters],
    queryFn: () => listEvaluationRuns(filters),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((run) => isActiveStatus(run.status)) ? ACTIVE_POLL_MS : false,
  })
}

export function useEvaluationDetail(runId: string | null) {
  return useQuery({
    queryKey: ['admin', 'evaluation', runId],
    queryFn: () => getEvaluationRun(runId as string),
    enabled: Boolean(runId),
    refetchInterval: (query) =>
      query.state.data && isActiveStatus(query.state.data.status) ? ACTIVE_POLL_MS : false,
  })
}
