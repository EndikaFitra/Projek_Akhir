import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { methodLabel } from '@/features/documents/format'
import {
  METRICS,
  bestCombined,
  bestScore,
  extraMetricKeys,
  formatScore,
  type MethodScoreRow,
} from '@/features/evaluation/types'
import { cn } from '@/lib/utils'

interface EvaluationMatrixProps {
  rows: MethodScoreRow[]
}

/** 3 methods × 6 metrics matrix with the best value per column highlighted. */
export function EvaluationMatrix({ rows }: EvaluationMatrixProps) {
  if (rows.length === 0) {
    return (
      <p className="rounded-lg border bg-card px-4 py-8 text-center text-sm text-muted-foreground">
        Run ini belum menyimpan skor per metode.
      </p>
    )
  }

  const extras = extraMetricKeys(rows)
  const topCombined = bestCombined(rows)

  const cellClass = (best: boolean) =>
    cn(
      'text-right whitespace-nowrap tabular-nums',
      best && 'bg-emerald-500/10 font-semibold text-emerald-700 dark:text-emerald-400',
    )

  return (
    <div className="overflow-x-auto rounded-lg border bg-card" data-testid="evaluation-matrix">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Metode</TableHead>
            {METRICS.map((metric) => (
              <TableHead key={metric.key} className="text-right">
                <span className="block">{metric.label}</span>
                <span className="text-[11px] font-normal text-muted-foreground">
                  {metric.stage}
                </span>
              </TableHead>
            ))}
            {extras.map((extra) => (
              <TableHead key={extra.key} className="text-right">
                {extra.label}
              </TableHead>
            ))}
            <TableHead className="text-right">Skor gabungan</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.method}>
              <TableCell className="font-medium">{methodLabel(row.method)}</TableCell>
              {METRICS.map((metric) => {
                const best = bestScore(rows, metric.key)
                const value = row.scores[metric.key] ?? null
                const isBest = best !== null && value === best
                return (
                  <TableCell
                    key={metric.key}
                    className={cellClass(isBest)}
                    data-best={isBest ? 'true' : undefined}
                  >
                    {formatScore(value)}
                    {isBest && <span className="sr-only"> (terbaik)</span>}
                  </TableCell>
                )
              })}
              {extras.map((extra) => {
                const values = rows
                  .map((candidate) => candidate.extras.find((item) => item.key === extra.key))
                  .map((item) => item?.value ?? null)
                const best = Math.max(...values.filter((value): value is number => value !== null))
                const value = row.extras.find((item) => item.key === extra.key)?.value ?? null
                const isBest = value !== null && value === best
                return (
                  <TableCell key={extra.key} className={cellClass(isBest)}>
                    {formatScore(value)}
                  </TableCell>
                )
              })}
              <TableCell
                className={cn(
                  'text-right font-semibold whitespace-nowrap tabular-nums',
                  topCombined !== null &&
                    row.combined === topCombined &&
                    'bg-primary/10 text-primary',
                )}
                data-best={
                  row.combined !== null && row.combined === topCombined ? 'true' : undefined
                }
              >
                {formatScore(row.combined)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
