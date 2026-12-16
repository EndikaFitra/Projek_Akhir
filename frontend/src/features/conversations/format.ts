export function latencyTotal(latency: Record<string, unknown> | null): number | null {
  if (!latency) return null
  const total = latency.total
  return typeof total === 'number' ? total : null
}

export function ratingLabel(rating: number | null): string {
  if (rating === 1) return 'Positif'
  if (rating === -1) return 'Negatif'
  return 'Tanpa rating'
}

export function conversationRoleLabel(role: string): string {
  if (role === 'assistant') return 'Asisten'
  if (role === 'user') return 'Pengguna'
  return role
}
