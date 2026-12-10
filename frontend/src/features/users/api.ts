import { request } from '@/api/client'
import type { AdminUserCreate, AdminUserUpdate, UserOut, UserRole } from '@/features/users/types'

export type ActiveFilter = '' | 'true' | 'false'

export interface UserFilters {
  q: string
  role: UserRole | ''
  isActive: ActiveFilter
  page: number
  size: number
}

export interface UserPage {
  items: UserOut[]
  total: number
  page: number
  size: number
}

function queryString(filters: UserFilters): string {
  const params = new URLSearchParams()
  if (filters.q) params.set('q', filters.q)
  if (filters.role) params.set('role', filters.role)
  if (filters.isActive) params.set('is_active', filters.isActive)
  params.set('page', String(filters.page))
  params.set('size', String(filters.size))
  return params.toString()
}

export function listUsers(filters: UserFilters): Promise<UserPage> {
  return request<UserPage>(`/admin/users?${queryString(filters)}`)
}

export function createUser(payload: AdminUserCreate): Promise<UserOut> {
  return request<UserOut>('/admin/users', { method: 'POST', body: payload })
}

export function updateUser(userId: string, patch: AdminUserUpdate): Promise<UserOut> {
  return request<UserOut>(`/admin/users/${userId}`, { method: 'PATCH', body: patch })
}

export function resetUserPassword(userId: string, newPassword: string): Promise<void> {
  return request<void>(`/admin/users/${userId}/reset-password`, {
    method: 'POST',
    body: { new_password: newPassword },
  })
}

export function deleteUser(userId: string): Promise<void> {
  return request<void>(`/admin/users/${userId}`, { method: 'DELETE' })
}
