/** Mirrors backend/app/schemas/auth.py. */

export type UserRole = 'investigator' | 'admin'

export interface CurrentUser {
  id: string
  email: string
  display_name: string
  role: UserRole
}
