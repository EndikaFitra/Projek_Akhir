import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { listUsers, type UserFilters } from '@/features/users/api'

export function useUsers(filters: UserFilters) {
  return useQuery({
    queryKey: ['admin', 'users', filters],
    queryFn: () => listUsers(filters),
    placeholderData: keepPreviousData,
  })
}
