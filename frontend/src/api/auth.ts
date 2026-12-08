import { apiRequest } from './client'

/** Backend contract: /api/v1/auth/* (BE-02). */

export type AuthUser = {
  id: number
  username: string
  email: string
  created_at: string
}

type TokenPair = {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
  expires_in: number
}

export type AuthSession = {
  user: AuthUser
  accessToken: string
  refreshToken: string
  /** Access token expiry, ms since epoch. */
  expiresAt: number
}

const SESSION_KEY = 'transcendence_session'

function toSession(user: AuthUser, tokens: TokenPair): AuthSession {
  return {
    user,
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    expiresAt: Date.now() + tokens.expires_in * 1000,
  }
}

export function loadSession(): AuthSession | null {
  const saved = sessionStorage.getItem(SESSION_KEY)
  if (!saved) return null
  try {
    return JSON.parse(saved) as AuthSession
  } catch {
    sessionStorage.removeItem(SESSION_KEY)
    return null
  }
}

export function saveSession(session: AuthSession | null): void {
  if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session))
  else sessionStorage.removeItem(SESSION_KEY)
}

export async function login(email: string, password: string): Promise<AuthSession> {
  const tokens = await apiRequest<TokenPair>('/api/v1/auth/login', {
    method: 'POST',
    body: { email, password },
  })
  const user = await apiRequest<AuthUser>('/api/v1/auth/me', { token: tokens.access_token })
  return toSession(user, tokens)
}

export async function register(
  username: string,
  email: string,
  password: string,
): Promise<AuthSession> {
  await apiRequest<AuthUser>('/api/v1/auth/register', {
    method: 'POST',
    body: { username, email, password },
  })
  return login(email, password)
}

/** Refresh tokens are single-use: the old one stops working after this call. */
export async function refresh(session: AuthSession): Promise<AuthSession> {
  const tokens = await apiRequest<TokenPair>('/api/v1/auth/refresh', {
    method: 'POST',
    body: { refresh_token: session.refreshToken },
  })
  return toSession(session.user, tokens)
}

export async function logout(session: AuthSession): Promise<void> {
  await apiRequest<void>('/api/v1/auth/logout', {
    method: 'POST',
    body: { refresh_token: session.refreshToken },
  })
}

export async function exchangeOAuthTicket(
  ticket: string
): Promise<AuthSession> {
  const tokens = await apiRequest<TokenPair>(
    '/api/v1/auth/oauth/exchange',
    {
      method: 'POST',
      body: { ticket },
    }
  )

  const user = await apiRequest<AuthUser>(
    '/api/v1/auth/me',
    { token: tokens.access_token }
  )

  return toSession(user, tokens)
}