import { useEffect, useRef } from 'react'
import { CircleAlert, CircleCheck, LoaderCircle, X } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useJob } from '@/features/documents/hooks'
import { isFinalJob } from '@/features/documents/types'

interface JobBannerProps {
  jobId: string
  label: string
  onSettled: (status: 'completed' | 'failed') => void
  onDismiss: () => void
}

/** Live ingestion status; refetches every 2 s until the job finishes. */
export function JobBanner({ jobId, label, onSettled, onDismiss }: JobBannerProps) {
  const job = useJob(jobId)
  const notified = useRef(false)
  const status = job.data?.status
  const final = isFinalJob(status)

  useEffect(() => {
    if (!isFinalJob(status) || notified.current) return
    notified.current = true
    onSettled(status as 'completed' | 'failed')
  }, [status, onSettled])

  const progress = Math.max(0, Math.min(100, job.data?.progress ?? 0))
  const badgeVariant =
    status === 'failed' ? 'destructive' : status === 'completed' ? 'success' : 'secondary'
  const badgeLabel = status === 'failed' ? 'Gagal' : status === 'completed' ? 'Selesai' : 'Berjalan'

  return (
    <div role="status" className="flex items-start gap-3 rounded-lg border bg-card p-3 shadow-sm">
      <div className="mt-0.5">
        {status === 'completed' ? (
          <CircleCheck className="size-4 text-emerald-600" aria-hidden="true" />
        ) : status === 'failed' ? (
          <CircleAlert className="size-4 text-destructive" aria-hidden="true" />
        ) : (
          <LoaderCircle className="size-4 animate-spin text-primary" aria-hidden="true" />
        )}
      </div>

      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{label}</p>
        <p className="text-xs text-muted-foreground">
          {job.isError
            ? 'Status job tidak dapat dimuat.'
            : `${job.data?.stage ?? 'menunggu'} · ${progress}%`}
        </p>
        <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
          <div
            className="h-full rounded-full bg-primary transition-all"
            style={{ width: `${progress}%` }}
          />
        </div>
        {job.data?.error_message && (
          <p className="mt-1 text-xs text-destructive">{job.data.error_message}</p>
        )}
      </div>

      <div className="flex items-center gap-2">
        <Badge variant={badgeVariant}>{badgeLabel}</Badge>
        {final && (
          <Button variant="ghost" size="icon-sm" onClick={onDismiss} aria-label="Tutup status job">
            <X className="size-3.5" aria-hidden="true" />
          </Button>
        )}
      </div>
    </div>
  )
}
