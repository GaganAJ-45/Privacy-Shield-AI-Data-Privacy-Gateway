import { Link, useMatch } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { appName } from './constants/app'
import AppRoutes from './routes/AppRoutes'
import AnimatedBackground from './components/layout/AnimatedBackground'
import PrivacyShieldLogo from './components/common/PrivacyShieldLogo'
import ThemeToggle from './components/common/ThemeToggle'
import Button from './components/common/Button'
import ThemeProvider from './context/ThemeContext'
import useAuth from './hooks/useAuth'
import Toast from './components/common/Toast'

export default function App() {
  const login = useMatch('/login')
  const register = useMatch('/register')
  const auth = login || register
  const { isAuthenticated, logout, loggingOut, logoutError, dismissLogoutError, isLoading } =
    useAuth()
  return (
    <ThemeProvider>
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
        {logoutError && isAuthenticated && (
          <div className="logout-error">
            <Toast variant="error" duration={0} onDismiss={dismissLogoutError}>
              <span>{logoutError}</span>
            </Toast>
          </div>
        )}
        <main className="grid place-items-center">
          <AppRoutes />
        </main>
      </div>
    </ThemeProvider>
  )
}
