import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

export default function NotFoundPage() {
  return (
    <section className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center">
      <p className="font-heading text-6xl font-semibold tracking-tight">404</p>
      <div className="space-y-1">
        <h1 className="font-heading text-xl font-semibold">Halaman tidak ditemukan</h1>
        <p className="max-w-sm text-sm text-muted-foreground">
          Alamat yang Anda buka tidak tersedia atau sudah dipindahkan.
        </p>
      </div>
      <div className="flex gap-2">
        <Button asChild>
          <Link to="/">Ke beranda</Link>
        </Button>
        <Button variant="outline" asChild>
          <Link to="/login">Masuk</Link>
        </Button>
      </div>
    </section>
  )
}
