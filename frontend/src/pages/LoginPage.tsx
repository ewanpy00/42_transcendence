import { Input } from '../components/ui/Input'
import { Button } from '../components/ui/Button'
import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth'
import OAuthButtons from '../components/auth/OAuthButtons'

function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const navigate = useNavigate()
  const { session, login } = useAuth()

  async function handleLogin(event: React.SubmitEvent<HTMLFormElement>) {
  event.preventDefault()
  setMessage('')

    try {
      setSubmitting(true)
      await login(email, password)
      navigate('/dashboard', { replace: true })
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : 'Login failed.'
      )
    } finally {
      setSubmitting(false)
    }
  }

  if (session) {
    return <Navigate to="/dashboard" replace />
  }

  return (
    <section>
      <h1>Welcome back!</h1>
      <p>Log in to Transcendence</p>
      <form onSubmit={handleLogin}>
        <Input
          id="email"
          label="Email"
          type="email"
          placeholder="Enter your email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />

        <Input
          id="password"
          label="Password"
          type="password"
          placeholder="Enter your password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />

        <Button type="submit" disabled={submitting}>
          {submitting ? 'Logging in...' : 'Log in'}
        </Button>
      </form>
      <OAuthButtons />
      <p role="status">{message}</p>
      <p>
        Don't have an account? <Link to="/register">Sign up</Link>
      </p>
    </section>
  )
}


export default LoginPage
