import { apiRequest } from './client'

export type Profile = {
  id: number
  username: string
  email: string
  role: 'teacher' | 'student' | null
  birth_date: string | null
  age: number | null
  gender: 'male' | 'female' | 'other' | null
  language: string | null
  bio: string | null
  auto_translate: boolean
  profile_complete: boolean
  missing_fields: string[]
}

export type ProfileUpdate = {
  username?: string
  role?: 'teacher' | 'student'
  birth_date?: string
  gender?: 'male' | 'female' | 'other'
  language?: string
  bio?: string | null
  auto_translate?: boolean
}

export type Language = {
  code: string
  name: string
}

export function getMyProfile(token: string) {
  return apiRequest<Profile>('/api/v1/users/me', {
    token,
  })
}

export function updateMyProfile(
  token: string,
  changes: ProfileUpdate
) {
  return apiRequest<Profile>('/api/v1/users/me', {
    method: 'PATCH',
    token,
    body: changes,
  })
}

export function getLanguages() {
  return apiRequest<Language[]>('/api/v1/languages')
}
