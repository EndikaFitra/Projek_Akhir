import { Quote } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { citationLocation, documentTitle } from '@/features/chat/format'
import type { Citation } from '@/features/chat/types'

interface CitationDialogProps {
  citation: Citation | null
  onClose: () => void
}

/** Modal with the cited source excerpt and its document location. */
export function CitationDialog({ citation, onClose }: CitationDialogProps) {
  if (!citation) return null

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-start gap-2">
            <Badge variant="outline" className="mt-0.5 shrink-0">
              {citation.n}
            </Badge>
            <span>{documentTitle(citation)}</span>
          </DialogTitle>
          <DialogDescription>{citationLocation(citation)}</DialogDescription>
        </DialogHeader>

        <div className="max-h-[55vh] overflow-y-auto rounded-lg border bg-muted/40 p-4 text-sm leading-relaxed">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <Quote className="size-3.5" aria-hidden="true" />
            Cuplikan sumber
          </p>
          <p className="whitespace-pre-wrap">{citation.snippet}</p>
        </div>

        <DialogFooter>
          <p className="mr-auto text-xs text-muted-foreground">
            ID chunk: <span className="font-mono">{citation.chunk_id}</span>
          </p>
          <DialogClose asChild>
            <Button variant="outline">Tutup</Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
