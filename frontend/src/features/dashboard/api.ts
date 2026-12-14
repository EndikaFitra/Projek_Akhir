import type { components } from '@/api/schema'
import { request } from '@/api/client'

export type AdminStats = components['schemas']['AdminStats']
export type DailyQuestions = components['schemas']['DailyQuestions']

export function getAdminStats(): Promise<AdminStats> {
  return request<AdminStats>('/admin/stats')
}
