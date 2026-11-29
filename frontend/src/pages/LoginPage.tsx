import { Input } from '../components/ui/Input'
import { Button } from '../components/ui/Button'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { mockLogin } from '../api/mockAuth'

function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const navigate = useNavigate()

  async function handleLogin(event: React.SubmitEvent<HTMLFormElement>) {
  event.preventDefault()
  setMessage('')

    try {
      await mockLogin(email, password)
      navigate('/dashboard')
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : 'Login failed.'
      )
    }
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

        <Button type="submit">Log in</Button>
      </form>
      <p role="status">{message}</p>
      <p>
        Don't have an account? <Link to="/register">Sign up</Link>
      </p>
    </section>
  )
}


export default LoginPage
