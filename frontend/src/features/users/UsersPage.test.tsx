import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ToastProvider } from '@/components/ToastProvider'
import UsersPage from '@/features/users/UsersPage'
import type { UserOut } from '@/features/users/types'

const admin: UserOut = {
  id: 'user-admin',
  email: 'admin@pens.ac.id',
  full_name: 'Admin PENS',
  role: 'admin',
  is_active: true,
  created_at: '2026-11-01T08:00:00Z',
  last_login_at: '2026-12-03T07:00:00Z',
}

const budi: UserOut = {
  id: 'user-budi',
  email: 'budi@pens.ac.id',
  full_name: 'Budi Santoso',
  role: 'user',
  is_active: true,
  created_at: '2026-11-10T08:00:00Z',
  last_login_at: null,
}

let users: UserOut[] = []
let postCalls = 0
let patchCalls = 0
let resetCalls = 0
let resetBody: Record<string, unknown> | null = null
let deleteCalls = 0

const server = setupServer(
  http.get('*/api/v1/admin/users', () =>
    HttpResponse.json({ items: users, total: users.length, page: 1, size: 20 }),
  ),
  http.post('*/api/v1/admin/users', async ({ request }) => {
    postCalls += 1
    const body = (await request.json()) as Record<string, unknown>
    const created: UserOut = {
      id: 'user-new',
      email: String(body.email),
      full_name: String(body.full_name),
      role: body.role === 'admin' ? 'admin' : 'user',
      is_active: true,
      created_at: '2026-12-03T10:00:00Z',
      last_login_at: null,
    }
    users = [...users, created]
    return HttpResponse.json(created, { status: 201 })
  }),
  http.patch('*/api/v1/admin/users/:userId', async ({ params, request }) => {
    patchCalls += 1
    const body = (await request.json()) as Partial<UserOut>
    users = users.map((user) => (user.id === params.userId ? { ...user, ...body } : user))
    const updated = users.find((user) => user.id === params.userId)
    return HttpResponse.json(updated ?? budi)
  }),
  http.post('*/api/v1/admin/users/:userId/reset-password', async ({ request }) => {
    resetCalls += 1
    resetBody = (await request.json()) as Record<string, unknown>
    return new HttpResponse(null, { status: 204 })
  }),
  http.delete('*/api/v1/admin/users/:userId', ({ params }) => {
    deleteCalls += 1
    users = users.filter((user) => user.id !== params.userId)
    return new HttpResponse(null, { status: 204 })
  }),
)

beforeAll(() => server.listen())
beforeEach(() => {
  users = [admin, budi]
  postCalls = 0
  patchCalls = 0
  resetCalls = 0
  resetBody = null
  deleteCalls = 0
})
afterEach(() => {
  cleanup()
  server.resetHandlers()
})
afterAll(() => server.close())

function renderUsersPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/admin/users']}>
          <Routes>
            <Route path="/admin/users" element={<UsersPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('UsersPage', () => {
  it('creates a user and shows it in the table', async () => {
    const user = userEvent.setup()
    renderUsersPage()

    expect(await screen.findByText('Budi Santoso')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Tambah pengguna' }))
    const dialog = await screen.findByRole('dialog')

    await user.type(within(dialog).getByLabelText('Nama lengkap'), 'Siti Aminah')
    await user.type(within(dialog).getByLabelText('Email'), 'siti@pens.ac.id')
    await user.type(within(dialog).getByLabelText('Password'), 'rahasia123')
    await user.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }))

    expect(await within(screen.getByRole('table')).findByText('Siti Aminah')).toBeInTheDocument()
    expect(postCalls).toBe(1)
    expect(screen.getByText('Pengguna ditambahkan')).toBeInTheDocument()
  })

  it('blocks submission when zod validation fails', async () => {
    const user = userEvent.setup()
    renderUsersPage()

    await user.click(await screen.findByRole('button', { name: 'Tambah pengguna' }))
    const dialog = await screen.findByRole('dialog')

    await user.type(within(dialog).getByLabelText('Email'), 'bukan-email')
    await user.type(within(dialog).getByLabelText('Password'), 'pendek')
    await user.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }))

    expect(await within(dialog).findByText('Nama wajib diisi')).toBeInTheDocument()
    expect(within(dialog).getByText('Format email tidak valid')).toBeInTheDocument()
    expect(within(dialog).getByText('Password minimal 8 karakter')).toBeInTheDocument()
    expect(postCalls).toBe(0)
  })

  it('validates and submits a password reset', async () => {
    const user = userEvent.setup()
    renderUsersPage()

    await user.click(await screen.findByRole('button', { name: 'Reset password Budi Santoso' }))
    const dialog = await screen.findByRole('dialog')

    await user.type(within(dialog).getByLabelText('Password baru'), 'passwordBaru')
    await user.type(within(dialog).getByLabelText('Ulangi password'), 'bedaSekali')
    await user.click(within(dialog).getByRole('button', { name: 'Reset password' }))

    expect(await within(dialog).findByText('Konfirmasi password tidak sama')).toBeInTheDocument()
    expect(resetCalls).toBe(0)

    await user.clear(within(dialog).getByLabelText('Ulangi password'))
    await user.type(within(dialog).getByLabelText('Ulangi password'), 'passwordBaru')
    await user.click(within(dialog).getByRole('button', { name: 'Reset password' }))

    expect(await screen.findByText('Password direset')).toBeInTheDocument()
    expect(resetCalls).toBe(1)
    expect(resetBody).toEqual({ new_password: 'passwordBaru' })
  })

  it('edits a user through PATCH', async () => {
    const user = userEvent.setup()
    renderUsersPage()

    await user.click(await screen.findByRole('button', { name: 'Edit Budi Santoso' }))
    const dialog = await screen.findByRole('dialog')

    const nameInput = within(dialog).getByLabelText('Nama lengkap')
    await user.clear(nameInput)
    await user.type(nameInput, 'Budi Santoso Baru')
    await user.click(within(dialog).getByRole('button', { name: 'Simpan perubahan' }))

    expect(
      await within(screen.getByRole('table')).findByText('Budi Santoso Baru'),
    ).toBeInTheDocument()
    expect(patchCalls).toBe(1)
    expect(screen.getByText('Perubahan disimpan')).toBeInTheDocument()
  })

  it('deletes a user only after confirmation', async () => {
    const user = userEvent.setup()
    renderUsersPage()

    await user.click(await screen.findByRole('button', { name: 'Hapus Budi Santoso' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Hapus pengguna?')).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Hapus pengguna' }))

    expect(await screen.findByText('Pengguna dihapus')).toBeInTheDocument()
    expect(within(screen.getByRole('table')).queryByText('Budi Santoso')).not.toBeInTheDocument()
    expect(deleteCalls).toBe(1)
  })
})
