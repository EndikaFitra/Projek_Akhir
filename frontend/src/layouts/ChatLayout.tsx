import { useState } from 'react'
import { LayoutDashboard, Menu } from 'lucide-react'
import { Link, Outlet } from 'react-router'

import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/AuthProvider'
import { SessionSidebar } from '@/features/chat/components/SessionSidebar'

export default function ChatLayout() {
  const { user } = useAuth()
  const [sidebarOpen, setSidebarOpen] = useState(false)

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <SessionSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-4 backdrop-blur md:hidden">
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => setSidebarOpen(true)}
            aria-label="Buka daftar percakapan"
          >
            <Menu className="size-4" aria-hidden="true" />
          </Button>
          <span className="min-w-0 flex-1 truncate font-heading text-sm font-semibold">
            Peraturan Akademik PENS
          </span>
          {user?.role === 'admin' && (
            <Button variant="ghost" size="icon-sm" asChild>
              <Link to="/admin" aria-label="Panel admin">
                <LayoutDashboard className="size-4" aria-hidden="true" />
              </Link>
            </Button>
          )}
        </header>

        <main className="flex min-h-0 flex-1 flex-col">
          <Outlet />
        </main>

        <footer className="shrink-0 border-t">
          <p className="mx-auto w-full max-w-3xl px-4 py-2 text-xs text-muted-foreground sm:px-6">
            Jawaban dihasilkan AI berdasarkan dokumen resmi. Verifikasi ke bagian akademik untuk
            keputusan penting.
          </p>
        </footer>
      </div>
    </div>
  )
}
