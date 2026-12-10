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
import { NativeSelect } from '@/components/ui/native-select'
import { useToast } from '@/components/ToastProvider'
import { createUser, updateUser } from '@/features/users/api'
import { USER_ROLES, type UserOut } from '@/features/users/types'

const userFormSchema = (creating: boolean) =>
  z
    .object({
      full_name: z
        .string()
        .trim()
        .min(1, 'Nama wajib diisi')
        .max(255, 'Nama maksimal 255 karakter'),
      email: z.string(),
      password: z.string(),
      role: z.enum(['admin', 'user']),
    })
    .superRefine((values, ctx) => {
      if (!creating) return
      if (!z.email().safeParse(values.email).success) {
        ctx.addIssue({ path: ['email'], code: 'custom', message: 'Format email tidak valid' })
      }
      if (values.password.length < 8) {
        ctx.addIssue({
          path: ['password'],
          code: 'custom',
          message: 'Password minimal 8 karakter',
        })
      } else if (values.password.length > 128) {
        ctx.addIssue({
          path: ['password'],
          code: 'custom',
          message: 'Password maksimal 128 karakter',
        })
      }
    })

type UserFormValues = z.infer<ReturnType<typeof userFormSchema>>

interface UserDialogProps {
  user?: UserOut
  onClose: () => void
  onSaved: (user: UserOut) => void
}

/** Create (no `user`) or edit (`user` set) dialog. */
export function UserDialog({ user, onClose, onSaved }: UserDialogProps) {
  const creating = !user
  const { show } = useToast()
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<UserFormValues>({
    resolver: zodResolver(userFormSchema(creating)),
    defaultValues: {
      full_name: user?.full_name ?? '',
      email: user?.email ?? '',
      password: '',
      role: user?.role ?? 'user',
    },
  })

  const submit = async (values: UserFormValues) => {
    try {
      if (user) {
        const updated = await updateUser(user.id, {
          full_name: values.full_name,
          role: values.role,
        })
        onSaved(updated)
      } else {
        const created = await createUser({
          email: values.email.trim().toLowerCase(),
          full_name: values.full_name,
          password: values.password,
          role: values.role,
        })
        onSaved(created)
      }
    } catch (error) {
      show({
        title: creating ? 'Gagal menambah pengguna' : 'Gagal menyimpan perubahan',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !isSubmitting && onClose()}>
      <DialogContent className="max-w-lg">
        <form
          className="space-y-4"
          noValidate
          onSubmit={(event) => void handleSubmit(submit)(event)}
        >
          <DialogHeader>
            <DialogTitle>{creating ? 'Tambah pengguna' : 'Edit pengguna'}</DialogTitle>
            <DialogDescription>
              {creating
                ? 'Akun baru langsung dapat masuk memakai email dan password ini.'
                : 'Perbarui nama atau peran. Password diubah lewat aksi reset password.'}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-1.5">
            <Label htmlFor="user-full-name">Nama lengkap</Label>
            <Input id="user-full-name" autoComplete="name" {...register('full_name')} />
            {errors.full_name && (
              <p className="text-xs text-destructive" role="alert">
                {errors.full_name.message}
              </p>
            )}
          </div>

          {creating ? (
            <div className="space-y-1.5">
              <Label htmlFor="user-email">Email</Label>
              <Input id="user-email" type="email" autoComplete="email" {...register('email')} />
              {errors.email && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.email.message}
                </p>
              )}
            </div>
          ) : (
            <div className="space-y-1">
              <p className="text-sm font-medium">Email</p>
              <p className="text-sm text-muted-foreground">{user.email}</p>
              <p className="text-xs text-muted-foreground">Email tidak dapat diubah.</p>
            </div>
          )}

          {creating && (
            <div className="space-y-1.5">
              <Label htmlFor="user-password">Password</Label>
              <Input
                id="user-password"
                type="password"
                autoComplete="new-password"
                {...register('password')}
              />
              {errors.password ? (
                <p className="text-xs text-destructive" role="alert">
                  {errors.password.message}
                </p>
              ) : (
                <p className="text-xs text-muted-foreground">Minimal 8 karakter.</p>
              )}
            </div>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="user-role">Peran</Label>
            <NativeSelect id="user-role" {...register('role')}>
              {USER_ROLES.map((entry) => (
                <option key={entry.value} value={entry.value}>
                  {entry.label}
                </option>
              ))}
            </NativeSelect>
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              {creating ? 'Buat pengguna' : 'Simpan perubahan'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
