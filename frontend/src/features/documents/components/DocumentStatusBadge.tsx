import { CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { statusIsBusy, statusLabel } from '@/features/documents/types'

interface DocumentStatusBadgeProps {
  status: string
  error?: string | null
}

export function DocumentStatusBadge({ status, error }: DocumentStatusBadgeProps) {
  if (status === 'ready') {
    return (
      <Badge variant="success">
        <CircleCheck className="size-3" aria-hidden="true" />
        {statusLabel(status)}
      </Badge>
    )
  }

  if (status === 'failed') {
    return (
      <span title={error ?? 'Ingestion gagal'}>
        <Badge variant="destructive">
          <CircleAlert className="size-3" aria-hidden="true" />
          {statusLabel(status)}
        </Badge>
      </span>
    )
  }

  return (
    <Badge
      variant="outline"
      className="border-sky-500/30 bg-sky-500/10 text-sky-700 dark:text-sky-400"
    >
      {statusIsBusy(status) && <LoaderCircle className="size-3 animate-spin" aria-hidden="true" />}
      {statusLabel(status)}
    </Badge>
  )
}
