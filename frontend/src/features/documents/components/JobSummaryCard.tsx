import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatDateTime, jobStageLabel } from '@/features/documents/format'
import type { IngestionJob } from '@/features/documents/types'

export function JobSummaryCard({ job }: { job: IngestionJob | null }) {
  if (!job) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Job terakhir</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            Belum ada job ingestion untuk dokumen ini.
          </p>
        </CardContent>
      </Card>
    )
  }

  const progress = Math.max(0, Math.min(100, job.progress))
  const variant =
    job.status === 'failed' ? 'destructive' : job.status === 'completed' ? 'success' : 'secondary'

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle className="text-base">Job terakhir</CardTitle>
        <Badge variant={variant}>{job.status}</Badge>
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <div className="flex items-center justify-between text-sm">
            <span>{jobStageLabel(job.stage)}</span>
            <span className="text-muted-foreground tabular-nums">{progress}%</span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
            <div
              className="h-full rounded-full bg-primary transition-all"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-muted-foreground">Mulai</dt>
            <dd>{formatDateTime(job.started_at)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Selesai</dt>
            <dd>{formatDateTime(job.finished_at)}</dd>
          </div>
        </dl>
        {job.error_message && (
          <p className="rounded-md border border-destructive/30 bg-destructive/10 p-2 text-sm text-destructive">
            {job.error_message}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
