import { keepPreviousData, useQuery } from '@tanstack/react-query'

import {
  getConversation,
  listConversations,
  type ConversationFilters,
} from '@/features/conversations/api'

export function useConversations(filters: ConversationFilters) {
  return useQuery({
    queryKey: ['admin', 'conversations', filters],
    queryFn: () => listConversations(filters),
    placeholderData: keepPreviousData,
  })
}

export function useConversationDetail(messageId: string | null) {
  return useQuery({
    queryKey: ['admin', 'conversation', messageId],
    queryFn: () => getConversation(messageId as string),
    enabled: Boolean(messageId),
    staleTime: 0,
  })
}
