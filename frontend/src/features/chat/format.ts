import type { Citation, SessionOut } from '@/features/chat/types'

const relative = new Intl.RelativeTimeFormat('id-ID', { numeric: 'auto' })
const absolute = new Intl.DateTimeFormat('id-ID', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

/** Short Indonesian relative time, falling back to a date for old sessions. */
export function formatRelativeTime(iso: string, now: number = Date.now()): string {
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) return ''
  const diff = then - now
  const minutes = Math.round(diff / 60_000)
  if (Math.abs(diff) < 60_000) return 'baru saja'
  if (Math.abs(diff) < 3_600_000) return relative.format(minutes, 'minute')
  const hours = Math.round(diff / 3_600_000)
  if (Math.abs(diff) < 86_400_000) return relative.format(hours, 'hour')
  const days = Math.round(diff / 86_400_000)
  if (Math.abs(diff) < 604_800_000) return relative.format(days, 'day')
  return absolute.format(new Date(then))
}

export function sessionTitle(session: Pick<SessionOut, 'title'>): string {
  const title = session.title?.trim()
  return title && title.length > 0 ? title : 'Percakapan baru'
}

/** `BAB V › Pasal 25 › (2)` for a cited chunk. */
export function citationLocation(citation: Citation): string {
  const parts = [citation.bab, citation.pasal, citation.ayat].filter((part): part is string =>
    Boolean(part && part.trim().length > 0),
  )
  return parts.length > 0 ? parts.join(' › ') : 'Sumber dokumen'
}

export function documentTitle(citation: Citation): string {
  return citation.title?.trim() || citation.doc_id
}
