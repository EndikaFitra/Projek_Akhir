import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

import { clearSession, type UserRole } from '@/api/client'
import App from '@/App'

const server = setupServer(
  http.get('*/api/v1/chat/sessions', () =>
    HttpResponse.json({ items: [], total: 0, page: 1, size: 50 }),
  ),
)

function tokenResponse(role: UserRole) {
  const isAdmin = role === 'admin'
  return {
    access_token: `access-${role}`,
    refresh_token: `refresh-${role}`,
    token_type: 'bearer',
    user: {
      id: '00000000-0000-0000-0000-000000000001',
      email: isAdmin ? 'admin@pens.ac.id' : 'user@pens.ac.id',
      full_name: isAdmin ? 'Admin PENS' : 'Mahasiswa PENS',
      role,
      is_active: true,
      created_at: '2026-12-03T00:00:00Z',
      last_login_at: null,
    },
  }
}

function renderAt(path: string) {
  window.history.pushState({}, '', path)
  return render(<App />)
}

beforeAll(() => server.listen())
afterEach(() => {
  cleanup()
  server.resetHandlers()
  clearSession()
  window.localStorage.clear()
  window.history.pushState({}, '', '/')
})
afterAll(() => server.close())

describe('login flow', () => {
  it('sends an admin to /admin', async () => {
    server.use(http.post('*/api/v1/auth/login', () => HttpResponse.json(tokenResponse('admin'))))
    const user = userEvent.setup()
    renderAt('/login')

    await user.type(screen.getByLabelText('Email'), 'admin@pens.ac.id')
    await user.type(screen.getByLabelText('Password'), 'rahasia123')
    await user.click(screen.getByRole('button', { name: /masuk/i }))

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    await waitFor(() => expect(window.location.pathname).toBe('/admin'))
  })

  it('sends a regular user to /chat', async () => {
    server.use(http.post('*/api/v1/auth/login', () => HttpResponse.json(tokenResponse('user'))))
    const user = userEvent.setup()
    renderAt('/login')

    await user.type(screen.getByLabelText('Email'), 'user@pens.ac.id')
    await user.type(screen.getByLabelText('Password'), 'rahasia123')
    await user.click(screen.getByRole('button', { name: /masuk/i }))

    expect(await screen.findByRole('heading', { name: 'Percakapan baru' })).toBeInTheDocument()
    await waitFor(() => expect(window.location.pathname).toBe('/chat'))
  })

  it('shows an error toast for invalid credentials', async () => {
    server.use(
      http.post('*/api/v1/auth/login', () =>
        HttpResponse.json(
          {
            error: {
              code: 'INVALID_CREDENTIALS',
              message: 'Email atau password salah',
              details: null,
            },
          },
          { status: 401 },
        ),
      ),
    )
    const user = userEvent.setup()
    renderAt('/login')

    await user.type(screen.getByLabelText('Email'), 'salah@pens.ac.id')
    await user.type(screen.getByLabelText('Password'), 'salah')
    await user.click(screen.getByRole('button', { name: /masuk/i }))

    expect(await screen.findByText('Email atau password salah')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
  })
})

describe('route guards', () => {
  it('redirects unauthenticated visitors to /login', async () => {
    renderAt('/admin')

    expect(await screen.findByRole('heading', { name: 'Masuk' })).toBeInTheDocument()
    await waitFor(() => expect(window.location.pathname).toBe('/login'))
  })

  it('redirects a user away from admin routes', async () => {
    window.localStorage.setItem('pens-rag.refresh-token', 'refresh-user')
    server.use(http.post('*/api/v1/auth/refresh', () => HttpResponse.json(tokenResponse('user'))))
    renderAt('/admin')

    expect(await screen.findByRole('heading', { name: 'Percakapan baru' })).toBeInTheDocument()
    await waitFor(() => expect(window.location.pathname).toBe('/chat'))
  })

  it('keeps ChatPage mounted and renders streamed answer when creating a session from /chat', async () => {
    window.localStorage.setItem('pens-rag.refresh-token', 'refresh-user')
    const created = {
      id: 'sess-live-1',
      title: 'Percakapan baru',
      created_at: '2026-12-16T06:00:00Z',
      updated_at: '2026-12-16T06:00:00Z',
    }
    server.use(
      http.post('*/api/v1/auth/refresh', () => HttpResponse.json(tokenResponse('user'))),
      http.post('*/api/v1/chat/sessions', () => HttpResponse.json(created, { status: 201 })),
      http.get('*/api/v1/chat/sessions/sess-live-1', () =>
        HttpResponse.json({ ...created, messages: [] }),
      ),
      http.post('*/api/v1/chat/sessions/sess-live-1/messages', () => {
        const frames: Array<[string, Record<string, unknown>]> = [
          ['start', { message_id: 'msg-1', session_id: 'sess-live-1' }],
          ['token', { delta: 'Jawaban langsung tampil.' }],
          ['citations', { citations: [] }],
          ['done', { message_id: 'msg-1', latency_ms: { total: 250 } }],
        ]
        const encoder = new TextEncoder()
        const stream = new ReadableStream<Uint8Array>({
          start(controller) {
            for (const [event, data] of frames) {
              controller.enqueue(
                encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
              )
            }
            controller.close()
          },
        })
        return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } })
      }),
    )
    const user = userEvent.setup()
    renderAt('/chat')

    expect(await screen.findByText('Ada yang ingin ditanyakan?')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Pertanyaan'), 'Apa syarat kelulusan?')
    await user.keyboard('{Enter}')

    expect(await screen.findByText('Jawaban langsung tampil.')).toBeInTheDocument()
    expect(screen.queryByText('Ada yang ingin ditanyakan?')).not.toBeInTheDocument()
    await waitFor(() => expect(window.location.pathname).toBe('/chat/sess-live-1'))
  })
})
