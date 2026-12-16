import { useState } from 'react'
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
import { Label } from '@/components/ui/label'
import { NativeSelect } from '@/components/ui/native-select'
import { useToast } from '@/components/ToastProvider'
import { reindexDocument } from '@/features/documents/api'
import {
  asChunkingMethod,
  CHUNKING_METHODS,
  type ChunkingMethod,
  type DocumentAccepted,
  type DocumentOut,
} from '@/features/documents/types'

interface ReindexDialogProps {
  document: DocumentOut
  onClose: () => void
  onAccepted: (accepted: DocumentAccepted) => void
}

export function ReindexDialog({ document, onClose, onAccepted }: ReindexDialogProps) {
  const { show } = useToast()
  const [method, setMethod] = useState<ChunkingMethod>(asChunkingMethod(document.chunking_method))
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    setBusy(true)
    try {
      const accepted = await reindexDocument(document.id, method)
      onAccepted(accepted)
      onClose()
    } catch (error) {
      show({
        title: 'Gagal memproses ulang',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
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
          <DialogTitle>Proses ulang dokumen</DialogTitle>
          <DialogDescription>
            Chunk dan vektor untuk “{document.title}” akan dibuat kembali. Pilih metode yang
            dipakai.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-1.5">
          <Label htmlFor="reindex-method">Metode chunking</Label>
          <NativeSelect
            id="reindex-method"
            value={method}
            onChange={(event) => setMethod(event.target.value as ChunkingMethod)}
          >
            {CHUNKING_METHODS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </NativeSelect>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Batal
          </Button>
          <Button type="button" onClick={() => void submit()} disabled={busy}>
            {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
            Proses ulang
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
