import { LoaderCircle } from 'lucide-react'

export function FullPageLoader({ label = 'Memuat…' }: { label?: string }) {
  return (
    <div
      className="flex min-h-screen flex-col items-center justify-center gap-3 bg-background text-muted-foreground"
      role="status"
      aria-live="polite"
    >
      <LoaderCircle className="size-6 animate-spin" aria-hidden="true" />
      <p className="text-sm">{label}</p>
    </div>
  )
}
