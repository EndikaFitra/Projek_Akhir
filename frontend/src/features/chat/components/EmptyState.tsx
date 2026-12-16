import { BookOpenCheck, Sparkles } from 'lucide-react'

import { cn } from '@/lib/utils'

const EXAMPLE_QUESTIONS = [
  'Bagaimana prosedur pengajuan cuti akademik?',
  'Berapa batas masa studi D4?',
  'Apa sanksi pelanggaran kode etik mahasiswa?',
]

interface EmptyStateProps {
  onExample: (question: string) => void
  disabled?: boolean
}

export function EmptyState({ onExample, disabled = false }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-6 py-10 text-center sm:py-16">
      <div className="flex size-14 items-center justify-center rounded-2xl bg-primary/10">
        <BookOpenCheck className="size-7 text-primary" aria-hidden="true" />
      </div>
      <div className="space-y-1.5">
        <h2 className="font-heading text-xl font-semibold tracking-tight">
          Ada yang ingin ditanyakan?
        </h2>
        <p className="mx-auto max-w-md text-sm text-muted-foreground">
          Tanyakan peraturan akademik PENS. Setiap jawaban menyertakan sumber dari dokumen resmi.
        </p>
      </div>
      <ul className="grid w-full max-w-lg gap-2 text-left">
        {EXAMPLE_QUESTIONS.map((question) => (
          <li key={question}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onExample(question)}
              className={cn(
                'flex w-full items-center gap-3 rounded-lg border bg-card px-4 py-3 text-sm transition-colors',
                'hover:border-primary/40 hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                'disabled:pointer-events-none disabled:opacity-60',
              )}
            >
              <Sparkles className="size-4 shrink-0 text-primary" aria-hidden="true" />
              <span>{question}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
