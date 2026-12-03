import { LayoutDashboard, LogOut, MessagesSquare } from 'lucide-react'
import { Link, Outlet, useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/AuthProvider'

export default function ChatLayout() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()

  const handleSignOut = async () => {
    await signOut()
    void navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="sticky top-0 z-20 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-3 px-4 sm:px-6">
          <Link to="/chat" className="flex items-center gap-2 font-heading font-semibold">
            <MessagesSquare className="size-5" aria-hidden="true" />
            <span className="hidden sm:inline">Peraturan Akademik PENS</span>
          </Link>

          <div className="min-w-0 flex-1" />

          {user?.role === 'admin' && (
            <Button variant="outline" size="sm" asChild>
              <Link to="/admin">
                <LayoutDashboard className="size-4" aria-hidden="true" />
                Panel Admin
              </Link>
            </Button>
          )}

          <div className="hidden text-right sm:block">
            <p className="max-w-40 truncate text-sm font-medium">{user?.full_name}</p>
            <p className="max-w-40 truncate text-xs text-muted-foreground">{user?.email}</p>
          </div>

          <Button variant="ghost" size="sm" onClick={() => void handleSignOut()}>
            <LogOut className="size-4" aria-hidden="true" />
            <span className="hidden sm:inline">Keluar</span>
          </Button>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-6 sm:px-6">
        <Outlet />
      </main>

      <footer className="border-t">
        <p className="mx-auto w-full max-w-6xl px-4 py-3 text-xs text-muted-foreground sm:px-6">
          Jawaban dihasilkan AI berdasarkan dokumen resmi. Verifikasi ke bagian akademik untuk
          keputusan penting.
        </p>
      </footer>
    </div>
  )
}
