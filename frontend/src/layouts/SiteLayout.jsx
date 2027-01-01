import { Link, Outlet, useLocation, useMatch } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowLeft } from 'lucide-react'
import { appName } from '../constants/app'
import AnimatedBackground from '../components/layout/AnimatedBackground'
import PrivacyShieldLogo from '../components/common/PrivacyShieldLogo'
import ThemeToggle from '../components/common/ThemeToggle'
import Button from '../components/common/Button'
import useAuth from '../hooks/useAuth'
import { useEntrance } from '../utils/motion'

export default function SiteLayout() {
  const login = useMatch('/login')
  const register = useMatch('/register')
  const auth = login || register
  const { pathname } = useLocation()
  const { isAuthenticated, logout, loggingOut, isLoading } = useAuth()
  return (
    <div className={`shell relative isolate grid min-h-svh${auth ? ' auth-shell' : ''}`}>
      <AnimatedBackground />
      <header className="masthead flex items-center justify-between">
        <Link to="/" className="brand inline-flex items-center">
          <PrivacyShieldLogo size={38} />
          {appName}
        </Link>
        <nav className="flex items-center" aria-label="Main">
          <ThemeToggle />
          {auth ? (
            <Link to="/" className="home-link" aria-label="Back to home">
              <ArrowLeft size={18} aria-hidden="true" />
              <span>Back to home</span>
            </Link>
          ) : isAuthenticated ? (
            <Button variant="outline" onClick={logout} loading={loggingOut}>
              Log out
            </Button>
          ) : (
            !isLoading && (
              <Button variant="outline" to="/login">
                Sign In
              </Button>
            )
          )}
        </nav>
      </header>
      <main className="grid place-items-center">
        <motion.div className="page" key={pathname} {...useEntrance()}>
          <Outlet />
        </motion.div>
      </main>
    </div>
  )
}
