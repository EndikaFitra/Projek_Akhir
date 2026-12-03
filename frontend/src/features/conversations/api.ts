import { request } from '@/api/client'
import type {
  ConversationDetail,
  ConversationMessage,
  RatingFilter,
} from '@/features/conversations/types'

export interface ConversationFilters {
  user: string
  dateFrom: string
  dateTo: string
  rating: RatingFilter
  page: number
  size: number
}

export interface ConversationPage {
  items: ConversationMessage[]
  total: number
  page: number
  size: number
}

export function listConversations(filters: ConversationFilters): Promise<ConversationPage> {
  const params = new URLSearchParams()
  if (filters.user) params.set('user', filters.user)
  if (filters.dateFrom) params.set('date_from', filters.dateFrom)
  if (filters.dateTo) params.set('date_to', filters.dateTo)
  if (filters.rating) params.set('rating', filters.rating)
  params.set('page', String(filters.page))
  params.set('size', String(filters.size))
  return request<ConversationPage>(`/admin/conversations?${params.toString()}`)
}

export function getConversation(messageId: string): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/admin/conversations/${messageId}`)
}
