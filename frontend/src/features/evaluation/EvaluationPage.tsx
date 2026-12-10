import { useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, LoaderCircle, Play, RefreshCw, Upload } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '@/api/client'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { NativeSelect } from '@/components/ui/native-select'
import { formatDateTime, methodLabel } from '@/features/documents/format'
import { ActiveMethodCard } from '@/features/evaluation/components/ActiveMethodCard'
import { EvaluationMatrix } from '@/features/evaluation/components/EvaluationMatrix'
import { ImportRunDialog } from '@/features/evaluation/components/ImportRunDialog'
import { MetricCharts } from '@/features/evaluation/components/MetricCharts'
import { OnlineEvaluationDialog } from '@/features/evaluation/components/OnlineEvaluationDialog'
import { RunHistory } from '@/features/evaluation/components/RunHistory'
import { useEvaluationDetail, useEvaluationRuns } from '@/features/evaluation/hooks'
import {
  normalizeSummary,
  runTypeLabel,
  statusLabel,
  statusVariant,
  type EvaluationRunDetail,
  type EvaluationRunOut,
  type EvaluationRunType,
} from '@/features/evaluation/types'

const PAGE_SIZE = 20

export default function EvaluationPage() {
  const queryClient = useQueryClient()
  const [runType, setRunType] = useState<EvaluationRunType | ''>('')
  const [page, setPage] = useState(1)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [importOpen, setImportOpen] = useState(false)
  const [onlineOpen, setOnlineOpen] = useState(false)

  const runsQuery = useEvaluationRuns({ runType, page, size: PAGE_SIZE })
  const defaultRun =
    runsQuery.data?.items.find((run) => run.status === 'completed' && run.run_type === 'offline') ??
    runsQuery.data?.items.find((run) => run.status === 'completed') ??
    runsQuery.data?.items[0]
  const activeId = selectedId ?? defaultRun?.id ?? null
  const detailQuery = useEvaluationDetail(activeId)
  const detail = detailQuery.data

  const invalidateRuns = () => {
    void queryClient.invalidateQueries({ queryKey: ['admin', 'evaluations'] })
    void queryClient.invalidateQueries({ queryKey: ['admin', 'evaluation'] })
  }

  const selectRun = (run: EvaluationRunOut) => setSelectedId(run.id)

  const handleImported = (run: EvaluationRunDetail) => {
    setImportOpen(false)
    setSelectedId(run.id)
    invalidateRuns()
  }

  const handleOnlineStarted = (run: EvaluationRunOut) => {
    setOnlineOpen(false)
    setSelectedId(run.id)
    invalidateRuns()
  }

  const rows = normalizeSummary(detail?.summary ?? null)
  const summaryError =
    detail?.summary && typeof detail.summary.error === 'string' ? detail.summary.error : null
  const judgeModel =
    detail?.config && typeof detail.config.judge_model === 'string'
      ? detail.config.judge_model
      : null
  const sampleSize =
    detail?.config && typeof detail.config.sample_size === 'number'
      ? detail.config.sample_size
      : null

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Evaluasi</h1>
          <p className="text-sm text-muted-foreground">
            Bandingkan metode chunking dan pantau kualitas jawaban chatbot.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setImportOpen(true)}>
            <Upload className="size-4" aria-hidden="true" />
            Impor run offline
          </Button>
          <Button size="sm" onClick={() => setOnlineOpen(true)}>
            <Play className="size-4" aria-hidden="true" />
            Jalankan evaluasi online
          </Button>
        </div>
      </div>

      <ActiveMethodCard />

      <Card>
        <CardHeader className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>Hasil run terpilih</CardTitle>
            <CardDescription>
              {detail
                ? `${detail.run_key} · ${formatDateTime(detail.finished_at ?? detail.started_at)}`
                : 'Pilih run dari riwayat di bawah.'}
            </CardDescription>
          </div>
          {detail && (
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline">{runTypeLabel(detail.run_type)}</Badge>
              <Badge variant={statusVariant(detail.status)}>{statusLabel(detail.status)}</Badge>
              {detail.methods.map((method) => (
                <Badge key={method} variant="secondary">
                  {methodLabel(method)}
                </Badge>
              ))}
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Muat ulang run terpilih"
                onClick={() => void detailQuery.refetch()}
                disabled={detailQuery.isFetching}
              >
                <RefreshCw
                  className={detailQuery.isFetching ? 'size-3.5 animate-spin' : 'size-3.5'}
                  aria-hidden="true"
                />
              </Button>
            </div>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {detailQuery.isError ? (
            <div className="space-y-2">
              <p className="flex items-center gap-2 text-sm text-destructive">
                <AlertTriangle className="size-4" aria-hidden="true" />
                Run evaluasi tidak dapat dimuat.
              </p>
              <p className="text-sm text-muted-foreground">
                {detailQuery.error instanceof ApiError
                  ? detailQuery.error.message
                  : 'Tidak dapat menghubungi server.'}
              </p>
              <Button variant="outline" size="sm" onClick={() => void detailQuery.refetch()}>
                Coba lagi
              </Button>
            </div>
          ) : !activeId ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Belum ada run untuk ditampilkan. Impor hasil eksperimen atau jalankan evaluasi online.
            </p>
          ) : !detail ? (
            <p className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
              <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
              Memuat hasil run…
            </p>
          ) : summaryError ? (
            <div className="space-y-1 rounded-lg border border-destructive/40 bg-destructive/5 p-4">
              <p className="flex items-center gap-2 text-sm font-medium text-destructive">
                <AlertTriangle className="size-4" aria-hidden="true" />
                Run gagal
              </p>
              <p className="text-sm text-muted-foreground">{summaryError}</p>
            </div>
          ) : detail.status === 'pending' || detail.status === 'running' ? (
            <p className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
              <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
              Evaluasi sedang berjalan. Skor akan muncul otomatis saat selesai.
            </p>
          ) : (
            <>
              {(judgeModel || sampleSize !== null) && (
                <p className="text-xs text-muted-foreground">
                  {judgeModel && <>Judge model: {judgeModel}</>}
                  {judgeModel && sampleSize !== null && ' · '}
                  {sampleSize !== null && <>Sampel: {sampleSize} jawaban</>}
                </p>
              )}
              <EvaluationMatrix rows={rows} />
              <MetricCharts rows={rows} />
            </>
          )}
        </CardContent>
      </Card>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-heading text-lg font-semibold">Riwayat run</h2>
          <div className="flex items-center gap-2">
            <NativeSelect
              aria-label="Filter tipe run"
              value={runType}
              onChange={(event) => {
                setRunType(event.target.value as EvaluationRunType | '')
                setPage(1)
              }}
              className="w-40"
            >
              <option value="">Semua tipe</option>
              <option value="offline">Offline</option>
              <option value="online">Online</option>
            </NativeSelect>
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Muat ulang riwayat run"
              onClick={() => void runsQuery.refetch()}
              disabled={runsQuery.isFetching}
            >
              <RefreshCw
                className={runsQuery.isFetching ? 'size-3.5 animate-spin' : 'size-3.5'}
                aria-hidden="true"
              />
            </Button>
          </div>
        </div>

        {runsQuery.isError ? (
          <Card>
            <CardContent className="flex flex-col items-start gap-3 pt-6">
              <p className="flex items-center gap-2 text-sm text-destructive">
                <AlertTriangle className="size-4" aria-hidden="true" />
                Riwayat run tidak dapat dimuat.
              </p>
              <p className="text-sm text-muted-foreground">
                {runsQuery.error instanceof ApiError
                  ? runsQuery.error.message
                  : 'Tidak dapat menghubungi server.'}
              </p>
              <Button variant="outline" size="sm" onClick={() => void runsQuery.refetch()}>
                Coba lagi
              </Button>
            </CardContent>
          </Card>
        ) : runsQuery.isPending ? (
          <div className="rounded-lg border bg-card px-4 py-10 text-center text-sm text-muted-foreground">
            Memuat riwayat run…
          </div>
        ) : (
          <RunHistory
            runs={runsQuery.data?.items ?? []}
            total={runsQuery.data?.total ?? 0}
            page={page}
            size={PAGE_SIZE}
            selectedId={activeId}
            onSelect={selectRun}
            onPageChange={setPage}
          />
        )}
      </div>

      {importOpen && (
        <ImportRunDialog onClose={() => setImportOpen(false)} onImported={handleImported} />
      )}
      {onlineOpen && (
        <OnlineEvaluationDialog
          onClose={() => setOnlineOpen(false)}
          onStarted={handleOnlineStarted}
        />
      )}
    </section>
  )
}
