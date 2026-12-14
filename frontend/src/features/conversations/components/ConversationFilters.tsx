import { RotateCcw, Search } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect } from '@/components/ui/native-select'
import type { RatingFilter } from '@/features/conversations/types'

export interface ConversationFilterValues {
  user: string
  dateFrom: string
  dateTo: string
  rating: RatingFilter
}

interface ConversationFiltersProps {
  values: ConversationFilterValues
  onChange: (patch: Partial<ConversationFilterValues>) => void
  onReset: () => void
  isFiltered: boolean
}

export function ConversationFilters({
  values,
  onChange,
  onReset,
  isFiltered,
}: ConversationFiltersProps) {
  return (
    <div className="grid gap-3 rounded-lg border bg-card p-3 sm:grid-cols-2 xl:grid-cols-6">
      <div className="space-y-1.5 xl:col-span-2">
        <Label htmlFor="conversation-user">Pengguna</Label>
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            id="conversation-user"
            value={values.user}
            onChange={(event) => onChange({ user: event.target.value })}
            placeholder="Email pengguna"
            className="pl-8"
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="conversation-rating">Rating</Label>
        <NativeSelect
          id="conversation-rating"
          value={values.rating}
          onChange={(event) => onChange({ rating: event.target.value as RatingFilter })}
        >
          <option value="">Semua rating</option>
          <option value="1">👍 Positif</option>
          <option value="-1">👎 Negatif</option>
        </NativeSelect>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="conversation-from">Dari tanggal</Label>
        <Input
          id="conversation-from"
          type="date"
          value={values.dateFrom}
          onChange={(event) => onChange({ dateFrom: event.target.value })}
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="conversation-to">Sampai tanggal</Label>
        <Input
          id="conversation-to"
          type="date"
          value={values.dateTo}
          onChange={(event) => onChange({ dateTo: event.target.value })}
        />
      </div>

      <div className="flex items-end">
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={onReset}
          disabled={!isFiltered}
          aria-label="Reset filter percakapan"
        >
          <RotateCcw className="size-4" aria-hidden="true" />
        </Button>
      </div>
    </div>
  )
}
