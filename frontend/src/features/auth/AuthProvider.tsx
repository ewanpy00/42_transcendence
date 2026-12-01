import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import * as authApi from '../../api/auth'
import type { AuthSession } from '../../api/auth'
import { ApiError } from '../../api/client'
import { AuthContext, type AuthContextValue } from './authContext'

/** Refresh the access token this long before it expires. */
const REFRESH_MARGIN_MS = 30_000

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSessionState] = useState<AuthSession | null>(() => authApi.loadSession())
  const sessionRef = useRef(session)
  const refreshInFlight = useRef<Promise<AuthSession | null> | null>(null)

  const setSession = useCallback((next: AuthSession | null) => {
    sessionRef.current = next
    authApi.saveSession(next)
    setSessionState(next)
  }, [])

  const refreshAccessToken = useCallback(async (): Promise<string | null> => {
    const current = sessionRef.current
    if (!current) return null

    // Refresh tokens are single-use: concurrent callers share one request,
    // otherwise the second one would be rejected and log the user out.
    if (!refreshInFlight.current) {
      refreshInFlight.current = authApi
        .refresh(current)
        .then((next) => {
          setSession(next)
          return next
        })
        .catch((error: unknown) => {
          // 401: the refresh token is expired or revoked, the session is over.
          // Network errors keep the session so a later attempt can succeed.
          if (error instanceof ApiError && error.status === 401) setSession(null)
          return null
        })
        .finally(() => {
          refreshInFlight.current = null
        })
    }
    const next = await refreshInFlight.current
    return next?.accessToken ?? null
  }, [setSession])

  const getAccessToken = useCallback(async (): Promise<string | null> => {
    const current = sessionRef.current
    if (!current) return null
    if (current.expiresAt - Date.now() > REFRESH_MARGIN_MS) return current.accessToken
    return refreshAccessToken()
  }, [refreshAccessToken])

  // Keep the access token fresh while the app is open (also right after a reload
  // if the stored token has already expired).
  useEffect(() => {
    if (!session) return
    const delay = Math.max(0, session.expiresAt - Date.now() - REFRESH_MARGIN_MS)
    const timer = window.setTimeout(() => void refreshAccessToken(), delay)
    return () => window.clearTimeout(timer)
  }, [session, refreshAccessToken])

  const login = useCallback(
    async (email: string, password: string) => {
      setSession(await authApi.login(email, password))
    },
    [setSession],
  )

  const register = useCallback(
    async (username: string, email: string, password: string) => {
      setSession(await authApi.register(username, email, password))
    },
    [setSession],
  )

  const logout = useCallback(async () => {
    const current = sessionRef.current
    setSession(null)
    if (current) {
      // Best effort: the local session is gone either way.
      await authApi.logout(current).catch(() => undefined)
    }
  }, [setSession])

  const value: AuthContextValue = useMemo(
    () => ({
      session,
      user: session?.user ?? null,
      login,
      register,
      logout,
      getAccessToken,
      refreshAccessToken,
    }),
    [session, login, register, logout, getAccessToken, refreshAccessToken],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
