import { useNavigate } from 'react-router-dom'
import { Button } from '../components/ui/Button'
import { getSession, logout } from '../api/mockAuth'

function DashboardPage() {
  const navigate = useNavigate()
  const session = getSession()

  function handleLogout() {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <section>
      <h1>Dashboard</h1>
      <p>Welcome, {session?.user.username ?? 'user'}!</p>

      <Button onClick={handleLogout}>
        Log out
      </Button>
    </section>
  )
}

export default DashboardPage
