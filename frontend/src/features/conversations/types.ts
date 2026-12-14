import type { components } from '@/api/schema'

export type ConversationMessage = components['schemas']['ConversationMessage']
export type ConversationDetail = components['schemas']['ConversationDetail']
export type ConversationContext = components['schemas']['ConversationContext']

export type RatingFilter = '' | '1' | '-1'
