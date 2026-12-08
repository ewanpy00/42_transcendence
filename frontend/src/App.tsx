import type { ReactNode } from 'react'
import {
  BrowserRouter,
  Routes,
  Route,
} from 'react-router-dom'

import MainLayout from './layouts/MainLayout'
import ProtectedRoute from './routes/ProtectedRoute'

import HomePage from './pages/HomePage'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import RegisterPage from './pages/RegisterPage'
import OAuthCallbackPage from './pages/OAuthCallbackPage'

import { AuthProvider, useAuth } from './features/auth'
import { SocketProvider } from './socket'

import './App.css'

/** One WebSocket per tab while the user is signed in (docs/WS_PROTOCOL.md). */
function RealtimeProvider({ children }: { children: ReactNode }) {
  const { session, getAccessToken, refreshAccessToken } = useAuth()

  return (
    <SocketProvider
      enabled={Boolean(session)}
      getToken={getAccessToken}
      refreshToken={refreshAccessToken}
      url={import.meta.env.VITE_WS_URL || undefined}
    >
      {children}
    </SocketProvider>
  )
}

function App() {
  return (
    <AuthProvider>
      <RealtimeProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<MainLayout />}>
              <Route path="/" element={<HomePage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/oauth/callback" element={<OAuthCallbackPage />} />
              <Route element={<ProtectedRoute />}>
                <Route
                  path="/dashboard"
                  element={<DashboardPage />}
                />
              </Route>
            </Route>
          </Routes>
        </BrowserRouter>
      </RealtimeProvider>
    </AuthProvider>
  )
}

export default App
