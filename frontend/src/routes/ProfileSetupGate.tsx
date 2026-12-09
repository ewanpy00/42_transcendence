import { useEffect, useState } from 'react'
import { Link, Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../features/auth'
import { getMyProfile } from '../api/profile'

type CheckStatus = 'loading' | 'complete' | 'incomplete' | 'error'

function ProfileSetupGate() {
  const { getAccessToken } = useAuth()
  const [status, setStatus] = useState<CheckStatus>('loading')

  useEffect(() => {
    let active = true

    async function checkProfile() {
      try {
        const token = await getAccessToken()
        if (!token) throw new Error('No login token')

        const profile = await getMyProfile(token)

        if (active) {
          setStatus(
            profile.profile_complete ? 'complete' : 'incomplete'
          )
        }
      } catch {
        if (active) setStatus('error')
      }
    }

    void checkProfile()

    return () => {
      active = false
    }
  }, [getAccessToken])

  if (status === 'loading') {
    return <p>Checking your profile...</p>
  }

  if (status === 'incomplete') {
    return <Navigate to="/profile" replace />
  }

  if (status === 'error') {
    return (
      <p role="alert">
        Could not check your profile. Check the backend
        connection or <Link to="/profile">open your profile</Link>.
      </p>
    )
  }

  return <Outlet />
}

export default ProfileSetupGate
