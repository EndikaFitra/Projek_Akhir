import { Link, Outlet } from 'react-router'

export default function RootLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="border-b">
        <nav className="mx-auto flex max-w-5xl items-center gap-4 px-6 py-4">
          <span className="font-heading font-semibold">Chatbot Peraturan Akademik PENS</span>
          <Link className="text-sm text-muted-foreground hover:text-foreground" to="/">
            Beranda
          </Link>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-10">
        <Outlet />
      </main>
      <footer className="border-t">
        <p className="mx-auto max-w-5xl px-6 py-4 text-sm text-muted-foreground">
          Proyek Akhir PENS 2026 — RAG untuk Peraturan Akademik
        </p>
      </footer>
    </div>
  )
}
