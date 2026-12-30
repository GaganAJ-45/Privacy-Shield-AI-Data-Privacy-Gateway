import { lazy, Suspense, useEffect } from 'react'
import { motion } from 'framer-motion'
import { useEntrance } from '../utils/motion'
import { Route, Routes, useLocation } from 'react-router-dom'
import { appName } from '../constants/app'
import Welcome from '../pages/Welcome'
import Placeholder from '../pages/Placeholder'
import AuthLayout from '../layouts/AuthLayout'
import Login from '../pages/Login'
import LoadingSpinner from '../components/common/LoadingSpinner'
import SessionGate from './SessionGate'
import ProtectedRoute from './ProtectedRoute'
import PublicOnlyRoute from './PublicOnlyRoute'
import Workspace from '../pages/Workspace'

const Register = lazy(() => import('../pages/Register'))

const pages = {
  '/dashboard': 'Analytics dashboard',
  '/settings': 'Settings',
}
const titles = {
  ...pages,
  '/login': 'Sign In',
  '/register': 'Create an account',
  '/chat': 'AI chat workspace',
}

export default function AppRoutes() {
  const { pathname } = useLocation()
  const entrance = useEntrance()
  useEffect(() => {
    const path = pathname.toLowerCase().replace(/\/+$/, '') || '/'
    document.title = path === '/' ? appName : (titles[path] || 'Page not found') + ' · ' + appName
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <motion.div className="page" key={pathname} {...entrance}>
      <Routes>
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
          <Route element={<ProtectedRoute />}>
            <Route path="/chat" element={<Workspace />} />
            {Object.entries(pages).map(([path, title]) => (
              <Route key={path} path={path} element={<Placeholder title={title} />} />
            ))}
          </Route>
        </Route>
        <Route path="*" element={<Placeholder title="Page not found" missing />} />
      </Routes>
    </motion.div>
  )
}
