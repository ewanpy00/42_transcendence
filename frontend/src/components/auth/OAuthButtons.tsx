
import { useEffect, useState } from 'react'
import { Button } from '../ui/Button'
import { apiGet } from '../../api/client'

type OAuthProvider = {
  name: string
  label: string
  login_url: string
}

function OAuthButtons() {
  const [providers, setProviders] = useState<OAuthProvider[]>([])
  const [message, setMessage] = useState('Loading login options...')

  useEffect(() => {
    let cancelled = false

    apiGet<OAuthProvider[]>('/api/v1/auth/oauth/providers')
      .then((available) => {
        if (cancelled) return

        setProviders(available)
        setMessage(
          available.length === 0
            ? 'Social login is not configured yet.'
            : ''
        )
      })
      .catch(() => {
        if (!cancelled) {
          setMessage('Social login is unavailable right now.')
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  function startLogin(provider: OAuthProvider) {
    if (!['google', 'github', '42'].includes(provider.name)) return

    const base = import.meta.env.VITE_API_BASE_URL || window.location.origin
    const url = new URL(
      `/api/v1/auth/oauth/${provider.name}/login`,
      base
    )

    window.location.assign(url.href)
  }

  return (
    <div>
      <p>Or continue with:</p>

      {providers.map((provider) => (
        <Button
          key={provider.name}
          onClick={() => startLogin(provider)}
        >
          {provider.label}
        </Button>
      ))}

      {message && <p role="status">{message}</p>}
    </div>
  )
}

export default OAuthButtons
