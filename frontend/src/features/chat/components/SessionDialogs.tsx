import { useState, type FormEvent } from 'react'
import { LoaderCircle } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { sessionTitle } from '@/features/chat/format'
import type { SessionOut } from '@/features/chat/types'

interface RenameSessionDialogProps {
  session: SessionOut | null
  busy: boolean
  onClose: () => void
  onRename: (title: string) => Promise<void>
}

export function RenameSessionDialog({
  session,
  busy,
  onClose,
  onRename,
}: RenameSessionDialogProps) {
  if (!session) return null
  return (
    <RenameSessionForm
      key={session.id}
      session={session}
      busy={busy}
      onClose={onClose}
      onRename={onRename}
    />
  )
}

function RenameSessionForm({
  session,
  busy,
  onClose,
  onRename,
}: RenameSessionDialogProps & { session: SessionOut }) {
  const [title, setTitle] = useState(session.title ?? '')

  const trimmed = title.trim()

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!trimmed || busy) return
    await onRename(trimmed)
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent className="max-w-md">
        <form className="space-y-4" onSubmit={(event) => void submit(event)}>
          <DialogHeader>
            <DialogTitle>Ganti nama percakapan</DialogTitle>
            <DialogDescription>Judul baru tampil di daftar percakapan Anda.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="session-title">Judul</Label>
            <Input
              id="session-title"
              value={title}
              maxLength={255}
              autoFocus
              aria-invalid={trimmed.length === 0}
              onChange={(event) => setTitle(event.target.value)}
            />
            {trimmed.length === 0 && (
              <p className="text-xs text-destructive">Judul tidak boleh kosong.</p>
            )}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Batal
            </Button>
            <Button type="submit" disabled={!trimmed || busy}>
              {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              Simpan
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

interface DeleteSessionDialogProps {
  session: SessionOut | null
  busy: boolean
  onClose: () => void
  onDelete: () => Promise<void>
}

export function DeleteSessionDialog({
  session,
  busy,
  onClose,
  onDelete,
}: DeleteSessionDialogProps) {
  if (!session) return null

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Hapus percakapan?</DialogTitle>
          <DialogDescription>
            “{sessionTitle(session)}” akan dihapus dari daftar Anda. Tindakan ini tidak dapat
            dibatalkan.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Batal
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={busy}
            onClick={() => void onDelete()}
          >
            {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
            Hapus
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
