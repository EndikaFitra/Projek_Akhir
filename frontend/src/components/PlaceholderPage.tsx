import { Construction } from 'lucide-react'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

interface PlaceholderPageProps {
  title: string
  description: string
}

export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <section className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Construction className="size-4" aria-hidden="true" />
            Segera hadir
          </CardTitle>
          <CardDescription>
            Halaman ini sudah terhubung ke rute dan guard admin; isinya dikerjakan pada task
            berikutnya.
          </CardDescription>
        </CardHeader>
        <CardContent />
      </Card>
    </section>
  )
}
