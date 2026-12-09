
import { Link, Outlet } from 'react-router-dom'
import { useAuth } from '../features/auth'
import { NotificationCenter } from '../features/notifications/NotificationCenter'

function MainLayout() {
  const { session } = useAuth()

  return (
    <div>
      <nav>
        <Link to="/">Home</Link>
        <Link to="/login">Login</Link>
        <Link to="/dashboard">Dashboard</Link>

        {(session || import.meta.env.DEV) && <NotificationCenter />}
      </nav>

      <main>
        <Outlet />
      </main>
    </div>
  )
}

export default MainLayout
