
import { useEffect, useState } from 'react'
import { Navigate, Outlet } from 'react-router-dom'
import { getSession, refreshSession } from '../api/mockAuth'

function ProtectedRoute() {
  const [session, setSession] = useState(() => getSession())

  useEffect(() => {
    const timer = window.setInterval(() => {
      const current = getSession()

      if (!current || current.expiresAt <= Date.now()) {
        setSession(null)
      } else if (current.expiresAt - Date.now() < 30000) {
        setSession(refreshSession())
      }
    }, 10000)

    return () => window.clearInterval(timer)
  }, [])

  if (!session) {
    return <Navigate to="/login" replace />
  }

  return <Outlet />
}

export default ProtectedRoute
