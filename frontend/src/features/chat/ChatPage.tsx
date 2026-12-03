import { MessagesSquare } from 'lucide-react'

import { Card, CardContent } from '@/components/ui/card'

const examples = [
  'Bagaimana prosedur pengajuan cuti akademik?',
  'Berapa batas masa studi D4?',
  'Apa sanksi pelanggaran kode etik mahasiswa?',
]

export default function ChatPage() {
  return (
    <section className="flex flex-1 flex-col gap-6">
      <div>
        <h1 className="font-heading text-2xl font-semibold tracking-tight">Percakapan</h1>
        <p className="text-sm text-muted-foreground">
          Tanyakan peraturan akademik dan telusuri sumber jawabannya.
        </p>
      </div>

      <Card className="flex-1 border-dashed">
        <CardContent className="flex flex-1 flex-col items-center justify-center gap-4 py-16 text-center">
          <div className="flex size-12 items-center justify-center rounded-full bg-muted">
            <MessagesSquare className="size-6 text-muted-foreground" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <h2 className="font-heading text-lg font-semibold">Mulai percakapan baru</h2>
            <p className="max-w-md text-sm text-muted-foreground">
              Antarmuka chat lengkap dengan streaming, sitasi, dan riwayat sesi tersedia pada
              TASK-21.
            </p>
          </div>
          <ul className="grid w-full max-w-xl gap-2 text-left text-sm text-muted-foreground">
            {examples.map((example) => (
              <li key={example} className="rounded-md border bg-background px-3 py-2">
                {example}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </section>
  )
}
