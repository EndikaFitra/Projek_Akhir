import { useCallback, useState } from 'react'
import { AlertTriangle, RefreshCw, UserPlus } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'

import { ApiError } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { useToast } from '@/components/ToastProvider'
import { useDebouncedValue } from '@/lib/useDebouncedValue'
import { deleteUser, updateUser } from '@/features/users/api'
import { PasswordResetDialog } from '@/features/users/components/PasswordResetDialog'
import { UserDialog } from '@/features/users/components/UserDialog'
import { UsersFilters, type UserFilterValues } from '@/features/users/components/UsersFilters'
import { UsersTable } from '@/features/users/components/UsersTable'
import { useUsers } from '@/features/users/hooks'
import type { UserOut } from '@/features/users/types'

const PAGE_SIZE = 20

const EMPTY_FILTERS: UserFilterValues = { q: '', role: '', isActive: '' }

export default function UsersPage() {
  const queryClient = useQueryClient()
  const { show } = useToast()
  const [filters, setFilters] = useState<UserFilterValues>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<UserOut | null>(null)
  const [resetTarget, setResetTarget] = useState<UserOut | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<UserOut | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [togglingId, setTogglingId] = useState<string | null>(null)

  const debouncedQ = useDebouncedValue(filters.q)
  const usersQuery = useUsers({
    q: debouncedQ,
    role: filters.role,
    isActive: filters.isActive,
    page,
    size: PAGE_SIZE,
  })

  const isFiltered = Object.values(filters).some((value) => value !== '')

  const invalidateUsers = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ['admin', 'users'] })
  }, [queryClient])

  const updateFilters = (patch: Partial<UserFilterValues>) => {
    setFilters((current) => ({ ...current, ...patch }))
    setPage(1)
  }

  const handleToggleActive = async (user: UserOut, isActive: boolean) => {
    setTogglingId(user.id)
    try {
      await updateUser(user.id, { is_active: isActive })
      invalidateUsers()
      show({
        title: isActive ? 'Pengguna diaktifkan' : 'Pengguna dinonaktifkan',
        description: user.full_name,
      })
    } catch (error) {
      show({
        title: 'Gagal mengubah status pengguna',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    } finally {
      setTogglingId(null)
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await deleteUser(deleteTarget.id)
      show({ title: 'Pengguna dihapus', description: deleteTarget.full_name })
      setDeleteTarget(null)
      if (usersQuery.data?.items.length === 1 && page > 1) setPage(page - 1)
      invalidateUsers()
    } catch (error) {
      show({
        title: 'Gagal menghapus pengguna',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    } finally {
      setDeleting(false)
    }
  }

  const users = usersQuery.data?.items ?? []

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Pengguna</h1>
          <p className="text-sm text-muted-foreground">Kelola akun, peran, dan akses chatbot.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void usersQuery.refetch()}
            disabled={usersQuery.isFetching}
            aria-label="Muat ulang daftar pengguna"
          >
            <RefreshCw
              className={usersQuery.isFetching ? 'size-4 animate-spin' : 'size-4'}
              aria-hidden="true"
            />
            Muat ulang
          </Button>
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <UserPlus className="size-4" aria-hidden="true" />
            Tambah pengguna
          </Button>
        </div>
      </div>

      <UsersFilters
        values={filters}
        onChange={updateFilters}
        onReset={() => {
          setFilters(EMPTY_FILTERS)
          setPage(1)
        }}
        isFiltered={isFiltered}
      />

      {usersQuery.isError ? (
        <Card>
          <CardContent className="flex flex-col items-start gap-3 pt-6">
            <p className="flex items-center gap-2 text-sm text-destructive">
              <AlertTriangle className="size-4" aria-hidden="true" />
              Daftar pengguna tidak dapat dimuat.
            </p>
            <p className="text-sm text-muted-foreground">
              {usersQuery.error instanceof ApiError
                ? usersQuery.error.message
                : 'Tidak dapat menghubungi server.'}
            </p>
            <Button variant="outline" size="sm" onClick={() => void usersQuery.refetch()}>
              Coba lagi
            </Button>
          </CardContent>
        </Card>
      ) : usersQuery.isPending ? (
        <div className="rounded-lg border bg-card px-4 py-10 text-center text-sm text-muted-foreground">
          Memuat pengguna…
        </div>
      ) : (
        <UsersTable
          users={users}
          total={usersQuery.data?.total ?? 0}
          page={page}
          size={PAGE_SIZE}
          togglingId={togglingId}
          onPageChange={setPage}
          onToggleActive={(user, isActive) => void handleToggleActive(user, isActive)}
          onEdit={setEditTarget}
          onResetPassword={setResetTarget}
          onDelete={setDeleteTarget}
        />
      )}

      {createOpen && (
        <UserDialog
          onClose={() => setCreateOpen(false)}
          onSaved={(user) => {
            setCreateOpen(false)
            show({ title: 'Pengguna ditambahkan', description: user.full_name })
            invalidateUsers()
          }}
        />
      )}

      {editTarget && (
        <UserDialog
          user={editTarget}
          onClose={() => setEditTarget(null)}
          onSaved={(user) => {
            setEditTarget(null)
            show({ title: 'Perubahan disimpan', description: user.full_name })
            invalidateUsers()
          }}
        />
      )}

      {resetTarget && (
        <PasswordResetDialog
          user={resetTarget}
          onClose={() => setResetTarget(null)}
          onReset={() => {
            show({
              title: 'Password direset',
              description: `Sesi ${resetTarget.full_name} telah dikeluarkan.`,
            })
            setResetTarget(null)
          }}
        />
      )}

      {deleteTarget && (
        <ConfirmDialog
          title="Hapus pengguna?"
          description={
            <>
              Akun <span className="font-medium text-foreground">{deleteTarget.full_name}</span> (
              {deleteTarget.email}) akan dihapus permanen. Riwayat percakapannya tetap tersimpan
              tanpa pemilik.
            </>
          }
          confirmLabel="Hapus pengguna"
          destructive
          busy={deleting}
          onConfirm={() => void confirmDelete()}
          onClose={() => setDeleteTarget(null)}
        />
      )}
    </section>
  )
}
