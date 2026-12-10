import { RotateCcw, Search } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect } from '@/components/ui/native-select'
import { USER_ROLES, type UserRole } from '@/features/users/types'
import type { ActiveFilter } from '@/features/users/api'

export interface UserFilterValues {
  q: string
  role: UserRole | ''
  isActive: ActiveFilter
}

interface UsersFiltersProps {
  values: UserFilterValues
  onChange: (patch: Partial<UserFilterValues>) => void
  onReset: () => void
  isFiltered: boolean
}

export function UsersFilters({ values, onChange, onReset, isFiltered }: UsersFiltersProps) {
  return (
    <div className="grid gap-3 rounded-lg border bg-card p-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="space-y-1.5 xl:col-span-2">
        <Label htmlFor="user-filter-q">Cari pengguna</Label>
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            id="user-filter-q"
            value={values.q}
            onChange={(event) => onChange({ q: event.target.value })}
            placeholder="Nama atau email"
            className="pl-8"
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="user-filter-role">Peran</Label>
        <NativeSelect
          id="user-filter-role"
          value={values.role}
          onChange={(event) => onChange({ role: event.target.value as UserRole | '' })}
        >
          <option value="">Semua peran</option>
          {USER_ROLES.map((entry) => (
            <option key={entry.value} value={entry.value}>
              {entry.label}
            </option>
          ))}
        </NativeSelect>
      </div>

      <div className="flex items-end gap-2">
        <div className="flex-1 space-y-1.5">
          <Label htmlFor="user-filter-status">Status</Label>
          <NativeSelect
            id="user-filter-status"
            value={values.isActive}
            onChange={(event) => onChange({ isActive: event.target.value as ActiveFilter })}
          >
            <option value="">Semua status</option>
            <option value="true">Aktif</option>
            <option value="false">Nonaktif</option>
          </NativeSelect>
        </div>
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={onReset}
          disabled={!isFiltered}
          aria-label="Reset filter pengguna"
        >
          <RotateCcw className="size-4" aria-hidden="true" />
        </Button>
      </div>
    </div>
  )
}
