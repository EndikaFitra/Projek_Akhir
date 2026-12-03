import { zodResolver } from '@hookform/resolvers/zod'
import { BookOpenCheck, LoaderCircle, MessagesSquare, ShieldCheck } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { Navigate, useNavigate } from 'react-router'
import { z } from 'zod'

import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useToast } from '@/components/ToastProvider'
import { landingPath, useAuth } from '@/features/auth/AuthProvider'

const loginSchema = z.object({
  email: z.email('Format email tidak valid'),
  password: z.string().min(1, 'Password wajib diisi'),
})

type LoginFormValues = z.infer<typeof loginSchema>

const benefits = [
  'Jawaban berbasis dokumen resmi PENS',
  'Sitasi BAB, Pasal, dan Ayat di setiap jawaban',
  'Riwayat percakapan tersimpan untuk ditinjau',
]

export default function LoginPage() {
  const { user, status, signIn } = useAuth()
  const { show } = useToast()
  const navigate = useNavigate()
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  if (status === 'authenticated' && user) {
    return <Navigate to={landingPath(user.role)} replace />
  }

  const onSubmit = handleSubmit(async (values) => {
    try {
      const signedIn = await signIn(values.email, values.password)
      show({ title: 'Berhasil masuk', description: `Selamat datang, ${signedIn.full_name}.` })
      void navigate(landingPath(signedIn.role), { replace: true })
    } catch (error) {
      show({
        title: 'Gagal masuk',
        description: error instanceof ApiError ? error.message : 'Tidak dapat menghubungi server.',
        variant: 'destructive',
      })
    }
  })

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <aside className="hidden flex-col justify-between bg-primary p-10 text-primary-foreground lg:flex">
        <div className="flex items-center gap-3">
          <BookOpenCheck className="size-6" aria-hidden="true" />
          <span className="font-heading text-lg font-semibold">Peraturan Akademik PENS</span>
        </div>
        <div className="max-w-md space-y-6">
          <h2 className="font-heading text-4xl leading-tight font-semibold tracking-tight">
            Tanyakan peraturan akademik, dapatkan jawaban beserta sumbernya.
          </h2>
          <ul className="space-y-3 text-sm text-primary-foreground/80">
            {benefits.map((benefit) => (
              <li key={benefit} className="flex items-start gap-3">
                <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                <span>{benefit}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-primary-foreground/60">
          Proyek Akhir PENS 2026 — Retrieval-Augmented Generation
        </p>
      </aside>

      <main className="flex items-center justify-center bg-background px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2 lg:hidden">
            <MessagesSquare className="size-5" aria-hidden="true" />
            <span className="font-heading font-semibold">Peraturan Akademik PENS</span>
          </div>

          <h1 className="font-heading text-2xl font-semibold tracking-tight">Masuk</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Gunakan akun kampus untuk mengakses chatbot dan panel admin.
          </p>

          <form className="mt-8 space-y-5" onSubmit={(event) => void onSubmit(event)} noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="nama@pens.ac.id"
                aria-invalid={Boolean(errors.email)}
                aria-describedby={errors.email ? 'email-error' : undefined}
                {...register('email')}
              />
              {errors.email && (
                <p id="email-error" className="text-xs text-destructive">
                  {errors.email.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                aria-invalid={Boolean(errors.password)}
                aria-describedby={errors.password ? 'password-error' : undefined}
                {...register('password')}
              />
              {errors.password && (
                <p id="password-error" className="text-xs text-destructive">
                  {errors.password.message}
                </p>
              )}
            </div>

            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              Masuk
            </Button>
          </form>

          <p className="mt-6 text-xs text-muted-foreground">
            Jawaban dihasilkan AI berdasarkan dokumen resmi. Verifikasi ke bagian akademik untuk
            keputusan penting.
          </p>
        </div>
      </main>
    </div>
  )
}
