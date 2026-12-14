import { RotateCcw, Search } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect } from '@/components/ui/native-select'
import {
  CHUNKING_METHODS,
  DOCUMENT_STATUSES,
  type ChunkingMethod,
  type DocumentStatus,
} from '@/features/documents/types'

export interface DocumentFilterValues {
  q: string
  status: DocumentStatus | ''
  category: string
  method: ChunkingMethod | ''
}

interface DocumentsFiltersProps {
  values: DocumentFilterValues
  onChange: (patch: Partial<DocumentFilterValues>) => void
  onReset: () => void
  isFiltered: boolean
}

export function DocumentsFilters({ values, onChange, onReset, isFiltered }: DocumentsFiltersProps) {
  return (
    <div className="grid gap-3 rounded-lg border bg-card p-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="space-y-1.5">
        <Label htmlFor="filter-q">Cari judul</Label>
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            id="filter-q"
            value={values.q}
            onChange={(event) => onChange({ q: event.target.value })}
            placeholder="Judul dokumen"
            className="pl-8"
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="filter-status">Status</Label>
        <NativeSelect
          id="filter-status"
          value={values.status}
          onChange={(event) => onChange({ status: event.target.value as DocumentStatus | '' })}
        >
          <option value="">Semua status</option>
          {DOCUMENT_STATUSES.map((entry) => (
            <option key={entry.value} value={entry.value}>
              {entry.label}
            </option>
          ))}
        </NativeSelect>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="filter-category">Kategori</Label>
        <Input
          id="filter-category"
          value={values.category}
          onChange={(event) => onChange({ category: event.target.value })}
          placeholder="Semua kategori"
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="filter-method">Metode chunking</Label>
        <div className="flex gap-2">
          <NativeSelect
            id="filter-method"
            value={values.method}
            onChange={(event) => onChange({ method: event.target.value as ChunkingMethod | '' })}
          >
            <option value="">Semua metode</option>
            {CHUNKING_METHODS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </NativeSelect>
          <Button
            type="button"
            variant="outline"
            size="icon"
            onClick={onReset}
            disabled={!isFiltered}
            aria-label="Reset filter"
          >
            <RotateCcw className="size-4" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </div>
  )
}
