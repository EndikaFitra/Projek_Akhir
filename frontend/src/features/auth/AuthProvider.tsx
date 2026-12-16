import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import {
  hasRefreshToken,
  onUnauthorized,
  refreshSession,
  type User,
  type UserRole,
} from '@/api/client'
import * as authApi from '@/features/auth/api'

type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

interface AuthContextValue {
  user: User | null
  status: AuthStatus
  signIn: (email: string, password: string) => Promise<User>
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function landingPath(role: UserRole): string {
  return role === 'admin' ? '/admin' : '/chat'
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')

  useEffect(() => {
    onUnauthorized(() => {
      setUser(null)
      setStatus('anonymous')
    })
    return () => onUnauthorized(null)
  }, [])

  useEffect(() => {
    let active = true
    async function bootstrap() {
      if (!hasRefreshToken()) {
        if (active) setStatus('anonymous')
        return
      }
      const session = await refreshSession()
      if (!active) return
      if (session) {
        setUser(session.user)
        setStatus('authenticated')
      } else {
        setUser(null)
        setStatus('anonymous')
      }
    }
    void bootstrap()
    return () => {
      active = false
    }
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    const session = await authApi.login(email, password)
    setUser(session.user)
    setStatus('authenticated')
    return session.user
  }, [])

  const signOut = useCallback(async () => {
    try {
      await authApi.logout()
    } finally {
      setUser(null)
      setStatus('anonymous')
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({ user, status, signIn, signOut }),
    [user, status, signIn, signOut],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>')
  return context
}
