
export type AuthUser = {
  username: string
  email: string
}

export type AuthSession = {
  user: AuthUser
  accessToken: string
  refreshToken: string
  expiresAt: number
}

const SESSION_KEY = 'transcendence_mock_session'

const accounts = new Map([
  ['demo@example.com', {
    username: 'demo',
    password: 'password123',
  }],
])

function createSession(user: AuthUser): AuthSession {
  const session = {
    user,
    accessToken: crypto.randomUUID(),
    refreshToken: crypto.randomUUID(),
    expiresAt: Date.now() + 2 * 60 * 1000,
  }

  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session))

  return session
}

export async function mockLogin(email: string, password: string) {
  const normalizedEmail = email.trim().toLowerCase()
  const account = accounts.get(normalizedEmail)

  if (!account || account.password !== password) {
    throw new Error('Invalid email or password.')
  }

  return createSession({
    username: account.username,
    email: normalizedEmail,
  })
}

export async function mockRegister(
  username: string,
  email: string,
  password: string,
) {
  const normalizedEmail = email.trim().toLowerCase()

  if (accounts.has(normalizedEmail)) {
    throw new Error('Email is already registered.')
  }

  if (username.trim().length < 3 || password.length < 8) {
    throw new Error('Invalid registration details.')
  }

  accounts.set(normalizedEmail, {
    username: username.trim(),
    password,
  })

  return createSession({
    username: username.trim(),
    email: normalizedEmail,
  })
}

export function getSession(): AuthSession | null {
  const saved = sessionStorage.getItem(SESSION_KEY)

  if (!saved) return null

  try {
    return JSON.parse(saved) as AuthSession
  } catch {
    sessionStorage.removeItem(SESSION_KEY)
    return null
  }
}

export function refreshSession(): AuthSession | null {
  const session = getSession()

  if (!session) return null

  const updated = {
    ...session,
    accessToken: crypto.randomUUID(),
    expiresAt: Date.now() + 2 * 60 * 1000,
  }

  sessionStorage.setItem(SESSION_KEY, JSON.stringify(updated))

  return updated
}

export function logout() {
  sessionStorage.removeItem(SESSION_KEY)
}
