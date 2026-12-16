import {
  clearSession,
  getRefreshToken,
  request,
  setSession,
  type TokenResponse,
  type User,
} from '@/api/client'

export async function login(email: string, password: string): Promise<TokenResponse> {
  const session = await request<TokenResponse>('/auth/login', {
    method: 'POST',
    body: { email, password },
    auth: false,
  })
  setSession(session)
  return session
}

export async function logout(): Promise<void> {
  const token = getRefreshToken()
  try {
    if (token) {
      await request<void>('/auth/logout', {
        method: 'POST',
        body: { refresh_token: token },
      })
    }
  } finally {
    clearSession()
  }
}

export async function me(): Promise<User> {
  return request<User>('/auth/me')
}
