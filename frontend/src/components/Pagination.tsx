import { ChevronLeft, ChevronRight } from 'lucide-react'

import { Button } from '@/components/ui/button'

interface PaginationProps {
  page: number
  size: number
  total: number
  onPageChange: (page: number) => void
  label?: string
}

/** Server-side pagination footer. */
export function Pagination({
  page,
  size,
  total,
  onPageChange,
  label = 'dokumen',
}: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / size))
  const start = total === 0 ? 0 : (page - 1) * size + 1
  const end = Math.min(total, page * size)

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t px-3 py-2.5 text-sm">
      <p className="text-muted-foreground">
        {start}–{end} dari {total} {label}
      </p>
      <div className="flex items-center gap-2">
        <span className="text-muted-foreground">
          Halaman {page} / {totalPages}
        </span>
        <Button
          type="button"
          variant="outline"
          size="icon-sm"
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          aria-label="Halaman sebelumnya"
        >
          <ChevronLeft className="size-4" aria-hidden="true" />
        </Button>
        <Button
          type="button"
          variant="outline"
          size="icon-sm"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          aria-label="Halaman berikutnya"
        >
          <ChevronRight className="size-4" aria-hidden="true" />
        </Button>
      </div>
    </div>
  )
}
