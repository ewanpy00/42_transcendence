import { createContext } from 'react'
import type { AuthSession, AuthUser } from '../../api/auth'

export type AuthContextValue = {
  session: AuthSession | null
  user: AuthUser | null
  login: (email: string, password: string) => Promise<void>
  register: (username: string, email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** A valid access token, refreshed first if it is about to expire. */
  getAccessToken: () => Promise<string | null>
  /** Force a refresh (e.g. after the WebSocket closed with 4401). */
  refreshAccessToken: () => Promise<string | null>
}

export const AuthContext = createContext<AuthContextValue | null>(null)
