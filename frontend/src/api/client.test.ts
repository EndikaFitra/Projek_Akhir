import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

import {
  ApiError,
  clearSession,
  onUnauthorized,
  refreshSession,
  request,
  setSession,
} from '@/api/client'

const server = setupServer()

function session(access: string, refresh: string) {
  return {
    access_token: access,
    refresh_token: refresh,
    token_type: 'bearer',
    user: {
      id: '00000000-0000-0000-0000-000000000001',
      email: 'user@pens.ac.id',
      full_name: 'Mahasiswa PENS',
      role: 'user' as const,
      is_active: true,
      created_at: '2026-12-03T00:00:00Z',
      last_login_at: null,
    },
  }
}

beforeAll(() => server.listen())
afterEach(() => {
  server.resetHandlers()
  clearSession()
  onUnauthorized(null)
})
afterAll(() => server.close())

describe('refresh interceptor', () => {
  it('refreshes once and retries the original request', async () => {
    setSession(session('access-old', 'refresh-old'))
    let refreshes = 0
    server.use(
      http.get('*/api/v1/secure', ({ request: incoming }) =>
        incoming.headers.get('Authorization') === 'Bearer access-new'
          ? HttpResponse.json({ ok: true })
          : HttpResponse.json(
              { error: { code: 'UNAUTHORIZED', message: 'Token kedaluwarsa' } },
              { status: 401 },
            ),
      ),
      http.post('*/api/v1/auth/refresh', () => {
        refreshes += 1
        return HttpResponse.json(session('access-new', 'refresh-new'))
      }),
    )

    await expect(request<{ ok: boolean }>('/secure')).resolves.toEqual({ ok: true })
    expect(refreshes).toBe(1)
  })

  it('clears the session and notifies when refresh fails', async () => {
    setSession(session('access-old', 'refresh-old'))
    const unauthorized = vi.fn()
    onUnauthorized(unauthorized)
    server.use(
      http.get('*/api/v1/secure', () =>
        HttpResponse.json(
          { error: { code: 'UNAUTHORIZED', message: 'Token kedaluwarsa' } },
          { status: 401 },
        ),
      ),
      http.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json(
          { error: { code: 'INVALID_REFRESH_TOKEN', message: 'Refresh token tidak valid' } },
          { status: 401 },
        ),
      ),
    )

    await expect(request('/secure')).rejects.toBeInstanceOf(ApiError)
    expect(unauthorized).toHaveBeenCalledTimes(1)
    expect(window.localStorage.getItem('pens-rag.refresh-token')).toBeNull()
  })

  it('returns null when there is no refresh token', async () => {
    await expect(refreshSession()).resolves.toBeNull()
  })
})
