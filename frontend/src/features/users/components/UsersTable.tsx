import { KeyRound, Pencil, Trash2 } from 'lucide-react'

import { Pagination } from '@/components/Pagination'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatDateTime } from '@/features/documents/format'
import { roleLabel, type UserOut } from '@/features/users/types'

interface UsersTableProps {
  users: UserOut[]
  total: number
  page: number
  size: number
  togglingId: string | null
  onPageChange: (page: number) => void
  onToggleActive: (user: UserOut, isActive: boolean) => void
  onEdit: (user: UserOut) => void
  onResetPassword: (user: UserOut) => void
  onDelete: (user: UserOut) => void
}

export function UsersTable({
  users,
  total,
  page,
  size,
  togglingId,
  onPageChange,
  onToggleActive,
  onEdit,
  onResetPassword,
  onDelete,
}: UsersTableProps) {
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Nama</TableHead>
            <TableHead>Email</TableHead>
            <TableHead>Peran</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Login terakhir</TableHead>
            <TableHead className="text-right">Aksi</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.length === 0 ? (
            <TableRow>
              <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                Belum ada pengguna yang cocok dengan filter ini.
              </TableCell>
            </TableRow>
          ) : (
            users.map((user) => (
              <TableRow key={user.id}>
                <TableCell className="max-w-[16rem] truncate font-medium">
                  {user.full_name}
                </TableCell>
                <TableCell className="max-w-[16rem] truncate">{user.email}</TableCell>
                <TableCell>
                  <Badge variant={user.role === 'admin' ? 'default' : 'secondary'}>
                    {roleLabel(user.role)}
                  </Badge>
                </TableCell>
                <TableCell>
                  <Badge variant={user.is_active ? 'success' : 'outline'}>
                    {user.is_active ? 'Aktif' : 'Nonaktif'}
                  </Badge>
                </TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">
                  {formatDateTime(user.last_login_at)}
                </TableCell>
                <TableCell>
                  <div className="flex items-center justify-end gap-1">
                    <Switch
                      checked={user.is_active}
                      label={`Status aktif ${user.full_name}`}
                      disabled={togglingId === user.id}
                      onCheckedChange={(checked) => onToggleActive(user, checked)}
                    />
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Edit ${user.full_name}`}
                      onClick={() => onEdit(user)}
                    >
                      <Pencil className="size-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Reset password ${user.full_name}`}
                      onClick={() => onResetPassword(user)}
                    >
                      <KeyRound className="size-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                      aria-label={`Hapus ${user.full_name}`}
                      onClick={() => onDelete(user)}
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
      <Pagination
        page={page}
        size={size}
        total={total}
        onPageChange={onPageChange}
        label="pengguna"
      />
    </div>
  )
}
