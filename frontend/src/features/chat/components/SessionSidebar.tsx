import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation, useNavigate } from 'react-router'
import { LogOut, MessageSquarePlus, MessagesSquare, Pencil, Trash2, X } from 'lucide-react'

import { ApiError } from '@/api/client'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useToast } from '@/components/ToastProvider'
import { cn } from '@/lib/utils'
import { useAuth } from '@/features/auth/AuthProvider'
import { deleteSession, listSessions, renameSession } from '@/features/chat/api'
import { formatRelativeTime, sessionTitle } from '@/features/chat/format'
import type { SessionOut } from '@/features/chat/types'
import { DeleteSessionDialog, RenameSessionDialog } from '@/features/chat/components/SessionDialogs'

interface SessionSidebarProps {
  open: boolean
  onClose: () => void
}

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.'
}

function roleLabel(role: string): string {
  return role === 'admin' ? 'Admin' : 'Pengguna'
}

/** Conversation history, new-chat action and the profile block. */
export function SessionSidebar({ open, onClose }: SessionSidebarProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const { user, signOut } = useAuth()
  const { show } = useToast()
  const [renaming, setRenaming] = useState<SessionOut | null>(null)
  const [deleting, setDeleting] = useState<SessionOut | null>(null)

  const activeId = /^\/chat\/([^/]+)$/.exec(location.pathname)?.[1] ?? null
  const sessions = useQuery({ queryKey: ['chat', 'sessions'], queryFn: () => listSessions() })

  const renameMutation = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => renameSession(id, title),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ['chat', 'sessions'] })
      void queryClient.invalidateQueries({ queryKey: ['chat', 'session', updated.id] })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteSession(id),
    onSuccess: (_data, id) => {
      queryClient.removeQueries({ queryKey: ['chat', 'session', id] })
      void queryClient.invalidateQueries({ queryKey: ['chat', 'sessions'] })
    },
  })

  const startNew = () => {
    onClose()
    void navigate('/chat')
  }

  const handleRename = async (title: string) => {
    if (!renaming) return
    try {
      await renameMutation.mutateAsync({ id: renaming.id, title })
      setRenaming(null)
      show({ title: 'Nama percakapan diperbarui' })
    } catch (error) {
      show({
        title: 'Gagal mengganti nama',
        description: errorMessage(error),
        variant: 'destructive',
      })
    }
  }

  const handleDelete = async () => {
    if (!deleting) return
    const id = deleting.id
    try {
      await deleteMutation.mutateAsync(id)
      setDeleting(null)
      show({ title: 'Percakapan dihapus' })
      if (activeId === id) void navigate('/chat', { replace: true })
    } catch (error) {
      show({
        title: 'Gagal menghapus percakapan',
        description: errorMessage(error),
        variant: 'destructive',
      })
    }
  }

  const handleSignOut = async () => {
    await signOut()
    void navigate('/login', { replace: true })
  }

  return (
    <>
      {open && (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-black/40 md:hidden"
          onClick={onClose}
          aria-label="Tutup daftar percakapan"
        />
      )}

      <aside
        aria-label="Daftar percakapan"
        className={cn(
          'fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r bg-sidebar text-sidebar-foreground transition-transform duration-200 md:static md:z-auto md:translate-x-0',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-14 items-center justify-between border-b px-3">
          <Link
            to="/chat"
            onClick={onClose}
            className="flex min-w-0 items-center gap-2 font-heading font-semibold"
          >
            <MessagesSquare className="size-5 shrink-0" aria-hidden="true" />
            <span className="truncate">Peraturan Akademik</span>
          </Link>
          <Button
            variant="ghost"
            size="icon-sm"
            className="md:hidden"
            onClick={onClose}
            aria-label="Tutup daftar percakapan"
          >
            <X className="size-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="p-3">
          <Button className="w-full justify-start" onClick={startNew}>
            <MessageSquarePlus className="size-4" aria-hidden="true" />
            Percakapan Baru
          </Button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
          <p className="px-2 py-1 text-xs font-medium text-muted-foreground">Riwayat</p>

          {sessions.isPending && (
            <div className="space-y-1.5 px-1" aria-hidden="true">
              {[0, 1, 2, 3].map((item) => (
                <div key={item} className="h-12 animate-pulse rounded-md bg-muted" />
              ))}
            </div>
          )}

          {sessions.isError && (
            <div className="space-y-2 px-2 py-2 text-xs text-muted-foreground">
              <p>Riwayat gagal dimuat.</p>
              <Button variant="outline" size="sm" onClick={() => void sessions.refetch()}>
                Coba lagi
              </Button>
            </div>
          )}

          {sessions.data && sessions.data.items.length === 0 && (
            <p className="px-2 py-3 text-xs text-muted-foreground">
              Belum ada percakapan. Mulai dengan pertanyaan baru.
            </p>
          )}

          {sessions.data && sessions.data.items.length > 0 && (
            <ul className="space-y-0.5">
              {sessions.data.items.map((session) => {
                const active = activeId === session.id
                return (
                  <li key={session.id} className="group relative">
                    <Link
                      to={`/chat/${session.id}`}
                      onClick={onClose}
                      aria-current={active ? 'page' : undefined}
                      className={cn(
                        'flex flex-col gap-0.5 rounded-md py-2 pr-16 pl-2 text-sm transition-colors',
                        active
                          ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                          : 'hover:bg-sidebar-accent/60',
                      )}
                    >
                      <span className="truncate font-medium">{sessionTitle(session)}</span>
                      <span className="text-xs text-muted-foreground">
                        {formatRelativeTime(session.updated_at)}
                      </span>
                    </Link>
                    <div className="absolute top-1/2 right-1 flex -translate-y-1/2 gap-0.5 md:opacity-0 md:transition-opacity md:group-focus-within:opacity-100 md:group-hover:opacity-100">
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Ganti nama ${sessionTitle(session)}`}
                        onClick={() => setRenaming(session)}
                      >
                        <Pencil className="size-3" aria-hidden="true" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Hapus ${sessionTitle(session)}`}
                        onClick={() => setDeleting(session)}
                      >
                        <Trash2 className="size-3" aria-hidden="true" />
                      </Button>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </div>

        <div className="border-t p-3">
          <div className="flex items-center gap-2">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{user?.full_name}</p>
              <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
            </div>
            {user && <Badge variant="secondary">{roleLabel(user.role)}</Badge>}
          </div>
          <div className="mt-2 flex gap-2">
            {user?.role === 'admin' && (
              <Button variant="outline" size="sm" className="flex-1" asChild>
                <Link to="/admin" onClick={onClose}>
                  Panel Admin
                </Link>
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              className={cn('justify-start', user?.role === 'admin' ? 'flex-1' : 'w-full')}
              onClick={() => void handleSignOut()}
            >
              <LogOut className="size-3.5" aria-hidden="true" />
              Keluar
            </Button>
          </div>
        </div>
      </aside>

      <RenameSessionDialog
        session={renaming}
        busy={renameMutation.isPending}
        onClose={() => setRenaming(null)}
        onRename={handleRename}
      />
      <DeleteSessionDialog
        session={deleting}
        busy={deleteMutation.isPending}
        onClose={() => setDeleting(null)}
        onDelete={handleDelete}
      />
    </>
  )
}
