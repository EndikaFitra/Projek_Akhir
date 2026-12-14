import { zodResolver } from '@hookform/resolvers/zod'
import { LoaderCircle } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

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
import { importEvaluationRun } from '@/features/evaluation/api'
import type { EvaluationRunDetail } from '@/features/evaluation/types'

const importSchema = z.object({
  run_key: z
    .string()
    .trim()
    .min(1, 'Nama folder run wajib diisi')
    .max(255, 'Maksimal 255 karakter')
    .regex(/^[\w.-]+$/, 'Hanya huruf, angka, titik, garis bawah, dan tanda hubung'),
})

type ImportFormValues = z.infer<typeof importSchema>

interface ImportRunDialogProps {
  onClose: () => void
  onImported: (run: EvaluationRunDetail) => void
}

export function ImportRunDialog({ onClose, onImported }: ImportRunDialogProps) {
  const { show } = useToast()
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ImportFormValues>({
    resolver: zodResolver(importSchema),
    defaultValues: { run_key: '' },
  })

  const submit = async (values: ImportFormValues) => {
    try {
      const run = await importEvaluationRun(values.run_key)
      show({
        title: 'Run eksperimen diimpor',
        description: `${run.run_key} · ${run.methods.length} metode`,
      })
      onImported(run)
    } catch (error) {
      show({
        title: 'Gagal mengimpor run',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !isSubmitting && onClose()}>
      <DialogContent className="max-w-md">
        <form
          className="space-y-4"
          noValidate
          onSubmit={(event) => void handleSubmit(submit)(event)}
        >
          <DialogHeader>
            <DialogTitle>Impor run offline</DialogTitle>
            <DialogDescription>
              Membaca{' '}
              <code className="font-mono text-xs">
                artifacts/experiments/&lt;run_key&gt;/summary.json
              </code>{' '}
              atau <code className="font-mono text-xs">summary.csv</code> dari server.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-1.5">
            <Label htmlFor="import-run-key">Nama folder run</Label>
            <Input
              id="import-run-key"
              placeholder="2026-12-03T10-00-00Z"
              autoComplete="off"
              {...register('run_key')}
            />
            {errors.run_key ? (
              <p className="text-xs text-destructive" role="alert">
                {errors.run_key.message}
              </p>
            ) : (
              <p className="text-xs text-muted-foreground">
                Hanya nama folder, bukan path lengkap.
              </p>
            )}
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              Impor run
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
