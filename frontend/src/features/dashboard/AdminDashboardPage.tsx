import { AlertTriangle } from 'lucide-react'

import { getActiveChunkingMethod } from '@/api/admin'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { QuestionsChart } from '@/features/dashboard/components/QuestionsChart'
import { StatsCards } from '@/features/dashboard/components/StatsCards'
import { useAdminStats } from '@/features/dashboard/hooks'
import { methodLabel } from '@/features/documents/format'
import { useQuery } from '@tanstack/react-query'

export default function AdminDashboardPage() {
  const statsQuery = useAdminStats()
  const settingsQuery = useQuery({
    queryKey: ['admin', 'settings'],
    queryFn: getActiveChunkingMethod,
    staleTime: 5 * 60_000,
  })

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Ringkasan knowledge base dan aktivitas chatbot.
          </p>
        </div>
        <Badge variant="outline">
          Metode aktif: {methodLabel(settingsQuery.data?.active_chunking_method ?? null)}
        </Badge>
      </div>

      {statsQuery.isError ? (
        <Card>
          <CardContent className="flex flex-col items-start gap-3 pt-6">
            <p className="flex items-center gap-2 text-sm text-destructive">
              <AlertTriangle className="size-4" aria-hidden="true" />
              Statistik tidak dapat dimuat.
            </p>
            <p className="text-sm text-muted-foreground">
              {statsQuery.error instanceof Error
                ? statsQuery.error.message
                : 'Tidak dapat menghubungi server.'}
            </p>
            <Button variant="outline" size="sm" onClick={() => void statsQuery.refetch()}>
              Coba lagi
            </Button>
          </CardContent>
        </Card>
      ) : statsQuery.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }, (_, index) => (
            <div
              key={index}
              className="h-[104px] animate-pulse rounded-xl border bg-card"
              aria-hidden="true"
            />
          ))}
        </div>
      ) : (
        <>
          <StatsCards stats={statsQuery.data} />
          <QuestionsChart data={statsQuery.data.questions_per_day} />
        </>
      )}
    </section>
  )
}
