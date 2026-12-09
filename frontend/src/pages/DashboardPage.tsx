
import { Link, useNavigate } from 'react-router-dom'
import { Avatar } from '../components/ui/Avatar'
import { Button } from '../components/ui/Button'
import { useAuth } from '../features/auth'
import { useSocket } from '../socket'
import './DashboardPage.css'

const REALTIME_LABELS: Record<string, string> = {
  idle: 'Offline',
  connecting: 'Connecting...',
  authenticating: 'Connecting...',
  connected: 'Connected',
  reconnecting: 'Reconnecting...',
  'auth-required': 'Sign in again',
  disconnected: 'Offline',
}

function DashboardPage() {
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const { status, isConnected } = useSocket()

  const username = user?.username ?? 'there'

  async function handleLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <section className="dashboard">
      <header className="dashboard-header">
        <div>
          <p className="dashboard-eyebrow">YOUR DASHBOARD</p>
          <h1>Welcome back, {username}! 👋</h1>
          <p>Ready to practice a language today?</p>
        </div>

        <div className="dashboard-account">
          <Avatar name={username} />
          <Button variant="secondary" onClick={handleLogout}>
            Log out
          </Button>
        </div>
      </header>

      <div className="dashboard-status">
        <span
          className={`dashboard-dot ${
            isConnected ? 'dashboard-dot--online' : ''
          }`}
        />
        Real-time connection: {REALTIME_LABELS[status] ?? status}
      </div>

      <div className="dashboard-grid">
        <section className="dashboard-card dashboard-card--hero">
          <span className="dashboard-card-icon">🎥</span>
          <h2>Find a language partner</h2>
          <p>
            Meet someone new, practice your language skills,
            and start a real-time conversation.
          </p>

          <Link
            className="dashboard-primary-link"
            to="/matchmaking"
          >
            Find a partner →
          </Link>

          <p className="dashboard-note">
            Matchmaking page integration is still pending.
          </p>
        </section>

        <section className="dashboard-card">
          <span className="dashboard-card-icon">👥</span>
          <h2>Online friends</h2>

          <div className="dashboard-empty">
            <p>No friend activity to display yet.</p>
            <span>
              Your online friends will appear here once the
              friends feature is connected.
            </span>
          </div>
        </section>

        <section className="dashboard-card">
          <span className="dashboard-card-icon">💬</span>
          <h2>Recent chats</h2>

          <div className="dashboard-empty">
            <p>No recent conversations to display yet.</p>
            <span>
              Your latest conversations will appear here
              once chat history is connected.
            </span>
          </div>
        </section>

        <section className="dashboard-card">
          <span className="dashboard-card-icon">👤</span>
          <h2>My profile</h2>
          <p>
            Update your language, personal information,
            and learning preferences.
          </p>

          <Link className="dashboard-secondary-link" to="/profile">
            Edit my profile →
          </Link>

          <p className="dashboard-note">
            Profile route available after FE1-04 is merged.
          </p>
        </section>
      </div>
    </section>
  )
}

export default DashboardPage
