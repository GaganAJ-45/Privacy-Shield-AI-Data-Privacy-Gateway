import { lazy, Suspense, useEffect } from 'react'
import SiteLayout from '../layouts/SiteLayout'
import WorkspaceLayout from '../layouts/WorkspaceLayout'
import { Route, Routes, useLocation } from 'react-router-dom'
import { appName } from '../constants/app'
import Welcome from '../pages/Welcome'
import Placeholder from '../pages/Placeholder'
import AuthLayout from '../layouts/AuthLayout'
import Login from '../pages/Login'
import LoadingSpinner from '../components/common/LoadingSpinner'
import SessionGate from './SessionGate'
import PublicOnlyRoute from './PublicOnlyRoute'
import Workspace from '../pages/Workspace'
const Dashboard = lazy(() => import('../pages/Dashboard'))
import Settings from '../pages/Settings'

const Register = lazy(() => import('../pages/Register'))
const Preview = import.meta.env.DEV ? lazy(() => import('../dev/ChatPreview')) : null

const pages = {
  '/dashboard': 'Dashboard',
  '/settings': 'Settings',
}
const titles = {
  ...pages,
  '/login': 'Sign In',
  '/register': 'Create an account',
  '/chat': 'AI chat workspace',
  ...(import.meta.env.DEV ? { '/dev/chat-preview': 'Chat development preview' } : {}),
}

export default function AppRoutes() {
  const { pathname } = useLocation()
  useEffect(() => {
    const path = pathname.toLowerCase().replace(/\/+$/, '') || '/'
    document.title = path === '/' ? appName : (titles[path] || 'Page not found') + ' · ' + appName
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route path="/" element={<Welcome />} />
        <Route element={<SessionGate />}>
          <Route element={<PublicOnlyRoute />}>
            <Route element={<AuthLayout />}>
              <Route path="/login" element={<Login />} />
              <Route
                path="/register"
                element={
                  <Suspense fallback={<LoadingSpinner />}>
                    <Register />
                  </Suspense>
                }
              />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<Placeholder title="Page not found" missing />} />
      </Route>
      <Route element={<WorkspaceLayout />}>
        <Route path="/chat" element={<Workspace />} />
        <Route
          path="/dashboard"
          element={
            <Suspense fallback={<LoadingSpinner />}>
              <Dashboard />
            </Suspense>
          }
        />
        <Route path="/settings" element={<Settings />} />
      </Route>
      {import.meta.env.DEV && (
        <Route
          element={
            <Suspense fallback={<LoadingSpinner />}>
              <Preview />
            </Suspense>
          }
        >
          <Route path="/dev/chat-preview" element={<Workspace />} />
        </Route>
      )}
    </Routes>
  )
}
