import { BookOpen } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { citationLocation, documentTitle } from '@/features/chat/format'
import type { Citation } from '@/features/chat/types'

interface CitationPanelProps {
  citations: Citation[]
  onCitationClick: (citation: Citation) => void
}

/** Source cards shown under an assistant answer. */
export function CitationPanel({ citations, onCitationClick }: CitationPanelProps) {
  if (citations.length === 0) return null

  return (
    <div className="space-y-2">
      <p className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        <BookOpen className="size-3.5" aria-hidden="true" />
        Sumber ({citations.length})
      </p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {citations.map((citation) => (
          <li key={`${citation.n}-${citation.chunk_id}`}>
            <button
              type="button"
              onClick={() => onCitationClick(citation)}
              className="flex h-full w-full flex-col gap-1 rounded-lg border bg-card p-3 text-left text-xs transition-colors hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              <span className="flex min-w-0 items-center gap-1.5">
                <Badge variant="secondary" className="shrink-0">
                  {citation.n}
                </Badge>
                <span className="truncate font-medium">{documentTitle(citation)}</span>
              </span>
              <span className="text-muted-foreground">{citationLocation(citation)}</span>
              <span className="line-clamp-2 text-muted-foreground">{citation.snippet}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
