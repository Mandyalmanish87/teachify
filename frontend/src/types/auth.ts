export interface UserProfile {
  id: string
  email: string
  display_name: string
  is_active: boolean
  created_at: string
}

export interface AuthStatusResponse {
  auth_required: boolean
  authenticated: boolean
  environment: string
  user: UserProfile | null
}

export interface AuthSessionResponse {
  authenticated: boolean
  auth_required: boolean
  user: UserProfile
  expires_at: string
}
