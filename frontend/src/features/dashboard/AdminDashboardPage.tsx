import { FileText, Layers, Users } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

const counters = [
  { label: 'Dokumen aktif', value: '—', icon: FileText },
  { label: 'Chunk terindeks', value: '—', icon: Layers },
  { label: 'Pengguna', value: '—', icon: Users },
]

export default function AdminDashboardPage() {
  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Ringkasan knowledge base dan aktivitas chatbot.
          </p>
        </div>
        <Badge variant="outline">Metode aktif: —</Badge>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {counters.map(({ label, value, icon: Icon }) => (
          <Card key={label}>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardDescription>{label}</CardDescription>
              <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
            </CardHeader>
            <CardContent>
              <p className="font-heading text-3xl font-semibold">{value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Statistik menyusul</CardTitle>
          <CardDescription>
            Kartu statistik dan grafik pertanyaan per hari akan terhubung ke API pada TASK-24.
          </CardDescription>
        </CardHeader>
      </Card>
    </section>
  )
}
