import { useState, type ChangeEvent } from 'react'
import { LoaderCircle } from 'lucide-react'

import { ApiError } from '@/api/client'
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
import { useToast } from '@/components/ToastProvider'
import { replaceDocumentFile } from '@/features/documents/api'
import { validateUploadFile } from '@/features/documents/fileValidation'
import { formatBytes } from '@/features/documents/format'
import type { DocumentAccepted, DocumentOut } from '@/features/documents/types'

interface ReplaceFileDialogProps {
  document: DocumentOut
  onClose: () => void
  onAccepted: (accepted: DocumentAccepted) => void
}

export function ReplaceFileDialog({ document, onClose, onAccepted }: ReplaceFileDialogProps) {
  const { show } = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const handleInput = (event: ChangeEvent<HTMLInputElement>) => {
    const next = event.target.files?.[0] ?? null
    if (!next) {
      setFile(null)
      return
    }
    const message = validateUploadFile(next)
    setError(message)
    setFile(message ? null : next)
  }

  const submit = async () => {
    if (!file) {
      setError('Pilih file pengganti terlebih dahulu.')
      return
    }
    setBusy(true)
    try {
      const accepted = await replaceDocumentFile(document.id, file)
      onAccepted(accepted)
      onClose()
    } catch (caught) {
      show({
        title: 'Gagal mengganti file',
        description:
          caught instanceof ApiError ? caught.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Ganti file dokumen</DialogTitle>
          <DialogDescription>
            File baru akan menggantikan sumber “{document.title}” dan memicu reindex.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-1.5">
          <Label htmlFor="replace-file">File pengganti</Label>
          <Input
            id="replace-file"
            type="file"
            accept=".pdf,.md,application/pdf,text/markdown"
            onChange={handleInput}
          />
          {file && <p className="text-xs text-muted-foreground">{formatBytes(file.size)}</p>}
          {error && <p className="text-xs text-destructive">{error}</p>}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Batal
          </Button>
          <Button type="button" onClick={() => void submit()} disabled={busy || !file}>
            {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
            Ganti & reindex
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
