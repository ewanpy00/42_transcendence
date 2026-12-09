import { Link, useNavigate } from 'react-router-dom'
import { Button } from '../components/ui/Button'
import { useAuth } from '../features/auth'
import { useSocket } from '../socket'

const REALTIME_LABELS: Record<string, string> = {
  idle: 'not started',
  connecting: 'connecting...',
  authenticating: 'connecting...',
  connected: 'connected',
  reconnecting: 'reconnecting...',
  'auth-required': 'sign in again',
  disconnected: 'offline',
}

function DashboardPage() {
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const { status } = useSocket()

  async function handleLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <section>
      <h1>Dashboard</h1>
      <p>Welcome, {user?.username ?? 'user'}!</p>
      <p>Real-time: {REALTIME_LABELS[status] ?? status}</p>
      <p>
        <Link to="/profile">Edit my profile</Link>
      </p>
      <Button onClick={handleLogout}>
        Log out
      </Button>
    </section>
  )
}

export default DashboardPage
