import { Navigate, Outlet, useLocation } from 'react-router'

import type { UserRole } from '@/api/client'
import { landingPath, useAuth } from '@/features/auth/AuthProvider'
import { FullPageLoader } from '@/components/FullPageLoader'

interface RequireAuthProps {
  roles?: UserRole[]
}

export function RequireAuth({ roles }: RequireAuthProps) {
  const { user, status } = useAuth()
  const location = useLocation()

  if (status === 'loading') return <FullPageLoader label="Memeriksa sesi…" />
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (roles && !roles.includes(user.role)) {
    return <Navigate to={landingPath(user.role)} replace />
  }
  return <Outlet />
}
