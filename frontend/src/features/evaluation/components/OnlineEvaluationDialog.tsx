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
import { startOnlineEvaluation } from '@/features/evaluation/api'
import type { EvaluationRunOut } from '@/features/evaluation/types'

const onlineSchema = z.object({
  sample_size: z
    .string()
    .trim()
    .min(1, 'Jumlah jawaban wajib diisi')
    .refine((value) => /^\d+$/.test(value), 'Ukuran sampel harus bilangan bulat')
    .refine((value) => Number(value) >= 1, 'Minimal 1 jawaban')
    .refine((value) => Number(value) <= 100, 'Maksimal 100 jawaban'),
})

type OnlineFormValues = z.infer<typeof onlineSchema>

interface OnlineEvaluationDialogProps {
  onClose: () => void
  onStarted: (run: EvaluationRunOut) => void
}

export function OnlineEvaluationDialog({ onClose, onStarted }: OnlineEvaluationDialogProps) {
  const { show } = useToast()
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<OnlineFormValues>({
    resolver: zodResolver(onlineSchema),
    defaultValues: { sample_size: '20' },
  })

  const submit = async (values: OnlineFormValues) => {
    const sampleSize = Number(values.sample_size)
    try {
      const accepted = await startOnlineEvaluation(sampleSize)
      show({
        title: 'Evaluasi online dijalankan',
        description: `Run ${accepted.run.run_key} mengevaluasi ${sampleSize} jawaban terakhir.`,
      })
      onStarted(accepted.run)
    } catch (error) {
      show({
        title: 'Gagal memulai evaluasi online',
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
            <DialogTitle>Jalankan evaluasi online</DialogTitle>
            <DialogDescription>
              Menilai <span className="font-medium text-foreground">Faithfulness</span> dan{' '}
              <span className="font-medium text-foreground">Answer Relevancy</span> dari sejumlah
              jawaban terakhir. Proses berjalan di latar belakang memakai metode chunking aktif.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-1.5">
            <Label htmlFor="online-sample-size">Jumlah jawaban</Label>
            <Input
              id="online-sample-size"
              type="number"
              min={1}
              max={100}
              step={1}
              {...register('sample_size')}
            />
            {errors.sample_size ? (
              <p className="text-xs text-destructive" role="alert">
                {errors.sample_size.message}
              </p>
            ) : (
              <p className="text-xs text-muted-foreground">Antara 1 dan 100 jawaban terbaru.</p>
            )}
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              Jalankan evaluasi
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
