
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { exchangeOAuthTicket, saveSession } from '../api/auth'

const errorMessages: Record<string, string> = {
  access_denied: 'Login cancelled.',
  email_unverified: 'Your account needs a verified email.',
  invalid_state: 'Login expired. Please try again.',
  provider_error: 'The login service had a problem.',
  invalid_request: 'Login failed.',
  unknown_provider: 'Unknown login service.',
}

function OAuthCallbackPage() {
  const [result] = useState(() => {
    const params = new URLSearchParams(window.location.search)

    return {
      ticket: params.get('ticket'),
      error: params.get('error'),
    }
  })

  const [message, setMessage] = useState(
    result.error
      ? errorMessages[result.error] ?? 'Login failed.'
      : result.ticket
        ? 'Finishing login...'
        : 'No login ticket found.'
  )

  const request = useRef<Promise<void> | null>(null)

  useEffect(() => {
    // Remove the temporary ticket from the address bar.
    window.history.replaceState(
      window.history.state,
      '',
      window.location.pathname
    )

    if (result.error || !result.ticket) return

    // Prevent exchanging the same ticket twice.
    if (!request.current) {
      request.current = exchangeOAuthTicket(result.ticket)
        .then((session) => saveSession(session))
    }

    let active = true

    request.current
      .then(() => {
        if (active) {
          window.location.replace('/dashboard')
        }
      })
      .catch((error) => {
        if (active) {
          setMessage(
            error instanceof Error
              ? error.message
              : 'Login failed.'
          )
        }
      })

    return () => {
      active = false
    }
  }, [result])

  return (
    <section>
      <h1>Social login</h1>
      <p role="status">{message}</p>
      <Link to="/login">Back to Login</Link>
    </section>
  )
}

export default OAuthCallbackPage
