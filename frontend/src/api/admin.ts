import { request } from '@/api/client'
import type { components } from '@/api/schema'

export type ChunkingMethod = components['schemas']['ChunkMethod']
export type ChunkingSettings = components['schemas']['ChunkingSettings']

export function getActiveChunkingMethod(): Promise<ChunkingSettings> {
  return request<ChunkingSettings>('/admin/settings')
}

export function updateActiveChunkingMethod(method: ChunkingMethod): Promise<ChunkingSettings> {
  return request<ChunkingSettings>('/admin/settings', {
    method: 'PATCH',
    body: { active_chunking_method: method },
  })
}
