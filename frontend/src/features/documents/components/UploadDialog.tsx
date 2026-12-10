import { useState, type ChangeEvent, type DragEvent } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { CloudUpload, LoaderCircle } from 'lucide-react'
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
import { NativeSelect } from '@/components/ui/native-select'
import { useToast } from '@/components/ToastProvider'
import { cn } from '@/lib/utils'
import { uploadDocument } from '@/features/documents/api'
import { MAX_UPLOAD_BYTES, validateUploadFile } from '@/features/documents/fileValidation'
import { formatBytes } from '@/features/documents/format'
import {
  CHUNKING_METHODS,
  type ChunkingMethod,
  type DocumentAccepted,
} from '@/features/documents/types'

const uploadSchema = z.object({
  title: z.string().max(500, 'Judul maksimal 500 karakter').optional(),
  category: z.string().max(100, 'Kategori maksimal 100 karakter').optional(),
  year: z
    .string()
    .optional()
    .refine((value) => !value || /^(19|20|21)\d{2}$/.test(value), {
      message: 'Tahun harus 4 digit (1900–2199)',
    }),
  method: z.enum(['recursive', 'hierarchical', 'semantic']),
})

type UploadFormValues = z.infer<typeof uploadSchema>

interface UploadDialogProps {
  activeMethod: ChunkingMethod
  onClose: () => void
  onAccepted: (accepted: DocumentAccepted) => void
}

export function UploadDialog({ activeMethod, onClose, onAccepted }: UploadDialogProps) {
  const { show } = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const {
    register,
    handleSubmit,
    getValues,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<UploadFormValues>({
    resolver: zodResolver(uploadSchema),
    defaultValues: { title: '', category: '', year: '', method: activeMethod },
  })

  const selectFile = (next: File) => {
    const error = validateUploadFile(next)
    setFileError(error)
    setFile(error ? null : next)
    if (!error && !getValues('title')?.trim()) {
      setValue('title', next.name.replace(/\.[^.]+$/, ''))
    }
  }

  const handleInput = (event: ChangeEvent<HTMLInputElement>) => {
    const next = event.target.files?.[0]
    if (next) selectFile(next)
  }

  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault()
    setDragging(false)
    const next = event.dataTransfer.files?.[0]
    if (next) selectFile(next)
  }

  const submit = async (values: UploadFormValues) => {
    if (!file) {
      setFileError('Pilih file PDF atau Markdown terlebih dahulu.')
      return
    }
    try {
      const accepted = await uploadDocument({
        file,
        title: values.title?.trim() || undefined,
        category: values.category?.trim() || undefined,
        year: values.year ? Number(values.year) : undefined,
        chunkingMethod: values.method,
      })
      onAccepted(accepted)
      onClose()
    } catch (error) {
      show({
        title: 'Gagal mengunggah dokumen',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !isSubmitting) onClose()
      }}
    >
      <DialogContent className="max-w-xl">
        <form className="space-y-4" onSubmit={(event) => void handleSubmit(submit)(event)}>
          <DialogHeader>
            <DialogTitle>Unggah dokumen</DialogTitle>
            <DialogDescription>
              PDF atau Markdown, maksimal {formatBytes(MAX_UPLOAD_BYTES)}. Ingestion berjalan di
              latar belakang.
            </DialogDescription>
          </DialogHeader>

          <label
            htmlFor="document-file"
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            className={cn(
              'flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-lg border-2 border-dashed px-4 py-8 text-center transition-colors',
              dragging ? 'border-primary bg-primary/5' : 'border-border hover:bg-muted/50',
              fileError && 'border-destructive/60',
            )}
          >
            <CloudUpload className="size-6 text-muted-foreground" aria-hidden="true" />
            <span className="text-sm font-medium">
              {file ? file.name : 'Tarik & lepas file di sini, atau klik untuk memilih'}
            </span>
            <span className="text-xs text-muted-foreground">
              {file ? formatBytes(file.size) : 'PDF atau Markdown (.md), maks 50 MB'}
            </span>
            <input
              id="document-file"
              type="file"
              accept=".pdf,.md,application/pdf,text/markdown"
              className="sr-only"
              aria-describedby={fileError ? 'document-file-error' : undefined}
              onChange={handleInput}
            />
          </label>
          {fileError && (
            <p id="document-file-error" className="text-xs text-destructive" role="alert">
              {fileError}
            </p>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="document-title">Judul</Label>
            <Input
              id="document-title"
              placeholder="Kosongkan untuk memakai nama file"
              {...register('title')}
            />
            {errors.title && <p className="text-xs text-destructive">{errors.title.message}</p>}
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="document-category">Kategori</Label>
              <Input id="document-category" placeholder="Akademik" {...register('category')} />
              {errors.category && (
                <p className="text-xs text-destructive">{errors.category.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="document-year">Tahun</Label>
              <Input
                id="document-year"
                inputMode="numeric"
                maxLength={4}
                placeholder="2024"
                {...register('year')}
              />
              {errors.year && <p className="text-xs text-destructive">{errors.year.message}</p>}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="document-method">Metode chunking</Label>
              <NativeSelect id="document-method" {...register('method')}>
                {CHUNKING_METHODS.map((method) => (
                  <option key={method.value} value={method.value}>
                    {method.label}
                    {method.value === activeMethod ? ' (direkomendasikan)' : ''}
                  </option>
                ))}
              </NativeSelect>
            </div>
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              Unggah & proses
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
