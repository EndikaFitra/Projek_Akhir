import type { components } from '@/api/schema'

export type User = components['schemas']['UserOut']
export type TokenResponse = components['schemas']['TokenResponse']
export type UserRole = User['role']

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
const REFRESH_STORAGE_KEY = 'pens-rag.refresh-token'

let accessToken: string | null = null
let refreshInFlight: Promise<TokenResponse | null> | null = null
let unauthorizedHandler: (() => void) | null = null

function readStoredRefreshToken(): string | null {
  try {
    return window.localStorage.getItem(REFRESH_STORAGE_KEY)
  } catch {
    return null
  }
}

let refreshToken: string | null = readStoredRefreshToken()

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export function setSession(session: TokenResponse): void {
  accessToken = session.access_token
  refreshToken = session.refresh_token
  try {
    window.localStorage.setItem(REFRESH_STORAGE_KEY, session.refresh_token)
  } catch {
    // Storage can be unavailable (private mode); the in-memory token still works.
  }
}

export function clearSession(): void {
  accessToken = null
  refreshToken = null
  try {
    window.localStorage.removeItem(REFRESH_STORAGE_KEY)
  } catch {
    // Ignore storage failures.
  }
}

export function hasRefreshToken(): boolean {
  return Boolean(refreshToken ?? readStoredRefreshToken())
}

export function getRefreshToken(): string | null {
  return refreshToken ?? readStoredRefreshToken()
}

export function onUnauthorized(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

/** Announce a lost session to the app shell (used by the SSE client too). */
export function notifyUnauthorized(): void {
  unauthorizedHandler?.()
}

/** Current in-memory access token (null before login or after a failed refresh). */
export function getAccessToken(): string | null {
  return accessToken
}

/** Absolute URL for a v1 path, honouring `VITE_API_BASE_URL`. */
export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`
}

/** Resolve an access token, refreshing once when the memory token is empty. */
export async function ensureAccessToken(): Promise<string | null> {
  if (accessToken) return accessToken
  const session = await refreshSession()
  return session?.access_token ?? null
}

async function parseError(response: Response): Promise<ApiError> {
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // Non-JSON error responses keep the generic message below.
  }
  const error = (body as { error?: { code?: string; message?: string; details?: unknown } } | null)
    ?.error
  return new ApiError(
    response.status,
    error?.code ?? `HTTP_${response.status}`,
    error?.message ?? (response.statusText || 'Permintaan gagal'),
    error?.details ?? null,
  )
}

/** Build an `ApiError` from a failed `Response` (uniform `{error:{...}}` body). */
export function readApiError(response: Response): Promise<ApiError> {
  return parseError(response)
}

/** Refresh the access token once; concurrent callers share the same request. */
export function refreshSession(): Promise<TokenResponse | null> {
  if (refreshInFlight) return refreshInFlight
  const token = getRefreshToken()
  if (!token) return Promise.resolve(null)

  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: token }),
      })
      if (!response.ok) {
        clearSession()
        return null
      }
      const session = (await response.json()) as TokenResponse
      setSession(session)
      return session
    } catch {
      clearSession()
      return null
    } finally {
      refreshInFlight = null
    }
  })()

  return refreshInFlight
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  auth?: boolean
  headers?: Record<string, string>
  signal?: AbortSignal
}

async function send<T>(path: string, options: RequestOptions, allowRefresh: boolean): Promise<T> {
  const headers = new Headers(options.headers)
  const isFormData = options.body instanceof FormData
  if (options.body !== undefined && !isFormData) headers.set('Content-Type', 'application/json')
  if (options.auth !== false && accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`)
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: options.method ?? (options.body === undefined ? 'GET' : 'POST'),
    headers,
    body:
      options.body === undefined
        ? undefined
        : isFormData
          ? (options.body as FormData)
          : JSON.stringify(options.body),
    signal: options.signal,
  })

  if (response.status === 401 && options.auth !== false) {
    if (allowRefresh) {
      const session = await refreshSession()
      if (session) return send<T>(path, options, false)
    }
    unauthorizedHandler?.()
  }

  if (!response.ok) throw await parseError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/** Perform an authenticated JSON request, refreshing the token once on 401. */
export function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return send<T>(path, options, true)
}
