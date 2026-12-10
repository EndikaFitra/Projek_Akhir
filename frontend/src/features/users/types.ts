import type { components } from '@/api/schema'

export type UserOut = components['schemas']['UserOut']
export type UserRole = components['schemas']['UserRole']
export type AdminUserCreate = components['schemas']['AdminUserCreate']
export type AdminUserUpdate = components['schemas']['AdminUserUpdate']

export const USER_ROLES: ReadonlyArray<{ value: UserRole; label: string }> = [
  { value: 'admin', label: 'Admin' },
  { value: 'user', label: 'Pengguna' },
]

export function roleLabel(role: UserRole): string {
  return USER_ROLES.find((entry) => entry.value === role)?.label ?? role
}
