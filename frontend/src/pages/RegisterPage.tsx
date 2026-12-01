
import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth'
import { Input } from '../components/ui/Input'
import { Button } from '../components/ui/Button'

function RegisterPage() {
	const [username, setUsername] = useState('')
	const [email, setEmail] = useState('')
	const [password, setPassword] = useState('')
	const [confirmPassword, setConfirmPassword] = useState('')
	const [message, setMessage] = useState('')
	const [submitting, setSubmitting] = useState(false)
	const navigate = useNavigate()
	const { session, register } = useAuth()

	async function handleRegister(event: React.SubmitEvent<HTMLFormElement>) {
	  event.preventDefault()
	  setMessage('')

	  if (username.trim().length < 3) {
	    setMessage('Username must be at least 3 characters.')
	    return
	  }

	  if (password.length < 8) {
	    setMessage('Password must be at least 8 characters.')
	    return
	  }

	  if (password !== confirmPassword) {
	    setMessage('Passwords do not match!')
	    return
	  }

	  try {
	    setSubmitting(true)
	    await register(username.trim(), email, password)
	    navigate('/dashboard', { replace: true })
	  } catch (error) {
	    setMessage(
	      error instanceof Error ? error.message : 'Registration failed.'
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
      <h1>Create an account</h1>
      <p>Join Transcendence!</p>

      <form onSubmit={handleRegister}>
        <Input
          id="username"
          label="Username"
          type="text"
          placeholder="Choose a username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          required
        />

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
          placeholder="Create a password"
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />

        <Input
          id="confirmPassword"
          label="Confirm password"
          type="password"
          placeholder="Repeat your password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(event) => setConfirmPassword(event.target.value)}
          required
        />

        <Button type="submit" disabled={submitting}>
          {submitting ? 'Creating account...' : 'Create account'}
        </Button>
      </form>

      <p role="status">{message}</p>

      <p>
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </section>
  )
}

export default RegisterPage
