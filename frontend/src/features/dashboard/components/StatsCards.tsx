import { FileText, Layers, MessagesSquare, Timer, ThumbsUp, Users } from 'lucide-react'

import { Card, CardContent, CardDescription, CardHeader } from '@/components/ui/card'
import type { AdminStats } from '@/features/dashboard/api'

const number = new Intl.NumberFormat('id-ID')

function latencyLabel(value: number | null): string {
  return value === null ? '—' : `${number.format(Math.round(value))} ms`
}

function ratioLabel(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)}%`
}

export function StatsCards({ stats }: { stats: AdminStats }) {
  const cards = [
    { label: 'Dokumen aktif', value: number.format(stats.documents), icon: FileText },
    { label: 'Chunk terindeks', value: number.format(stats.chunks), icon: Layers },
    { label: 'Pengguna', value: number.format(stats.users), icon: Users },
    {
      label: 'Pertanyaan hari ini',
      value: number.format(stats.questions_today),
      icon: MessagesSquare,
    },
    { label: 'Rata-rata latensi', value: latencyLabel(stats.avg_latency_ms), icon: Timer },
    {
      label: 'Feedback positif',
      value: ratioLabel(stats.positive_feedback_ratio),
      icon: ThumbsUp,
    },
  ]

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {cards.map(({ label, value, icon: Icon }) => (
        <Card key={label}>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardDescription>{label}</CardDescription>
            <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <p className="font-heading text-3xl font-semibold tracking-tight">{value}</p>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
