import { Navigate } from 'react-router'

import { FullPageLoader } from '@/components/FullPageLoader'
import { landingPath, useAuth } from '@/features/auth/AuthProvider'

export default function HomeRedirect() {
  const { user, status } = useAuth()

  if (status === 'loading') return <FullPageLoader />
  return <Navigate to={user ? landingPath(user.role) : '/login'} replace />
}
