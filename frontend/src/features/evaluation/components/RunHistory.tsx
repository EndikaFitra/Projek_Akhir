import { Eye } from 'lucide-react'

import { Pagination } from '@/components/Pagination'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatDateTime, methodLabel } from '@/features/documents/format'
import {
  runTypeLabel,
  statusLabel,
  statusVariant,
  type EvaluationRunOut,
} from '@/features/evaluation/types'
import { cn } from '@/lib/utils'

interface RunHistoryProps {
  runs: EvaluationRunOut[]
  total: number
  page: number
  size: number
  selectedId: string | null
  onSelect: (run: EvaluationRunOut) => void
  onPageChange: (page: number) => void
}

export function RunHistory({
  runs,
  total,
  page,
  size,
  selectedId,
  onSelect,
  onPageChange,
}: RunHistoryProps) {
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Run</TableHead>
            <TableHead>Tipe</TableHead>
            <TableHead>Metode</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Waktu</TableHead>
            <TableHead className="text-right">Aksi</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.length === 0 ? (
            <TableRow>
              <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                Belum ada run evaluasi. Impor hasil eksperimen atau jalankan evaluasi online.
              </TableCell>
            </TableRow>
          ) : (
            runs.map((run) => (
              <TableRow
                key={run.id}
                className={cn(run.id === selectedId && 'bg-muted/60')}
                data-selected={run.id === selectedId ? 'true' : undefined}
              >
                <TableCell className="max-w-[18rem] truncate font-mono text-xs">
                  {run.run_key}
                </TableCell>
                <TableCell>
                  <Badge variant="outline">{runTypeLabel(run.run_type)}</Badge>
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {run.methods.map((method) => methodLabel(method)).join(', ') || '—'}
                </TableCell>
                <TableCell>
                  <Badge variant={statusVariant(run.status)}>{statusLabel(run.status)}</Badge>
                </TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">
                  {formatDateTime(run.finished_at ?? run.started_at ?? run.created_at)}
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Lihat run ${run.run_key}`}
                    onClick={() => onSelect(run)}
                  >
                    <Eye className="size-3.5" aria-hidden="true" />
                  </Button>
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
      <Pagination page={page} size={size} total={total} onPageChange={onPageChange} label="run" />
    </div>
  )
}
