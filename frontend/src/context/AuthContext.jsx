import { createContext, useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  getCurrentUser,
  initializeCsrf,
  loginUser,
  logoutUser,
  registerUser,
} from '../services/authService'
import { safeMessage } from '../services/api'

export const AuthContext = createContext(null)
const anonymous = { user: null, isLoading: false, error: null, expired: false }
function sessionEnded(error) {
  return error.status === 401 && ['AUTHENTICATION_REQUIRED', 'SESSION_EXPIRED'].includes(error.code)
}

export default function AuthProvider({ children }) {
  const navigate = useNavigate()
  const [session, setSession] = useState({ ...anonymous, isLoading: true })
  const [loggingOut, setLoggingOut] = useState(false)
  const [logoutError, setLogoutError] = useState(null)
  const checking = useRef(null)
  const mutation = useRef(false)

  // A late session lookup must not overwrite a completed sign-in or sign-out.
  const refreshUser = useCallback(async ({ afterLogin = false, resuming = false } = {}) => {
    if (checking.current || mutation.current) return
    const ticket = {}
    checking.current = ticket
    setSession({ ...anonymous, isLoading: true })
    try {
      if (afterLogin) await initializeCsrf()
      const user = await getCurrentUser()
      if (checking.current === ticket) setSession({ ...anonymous, user })
    } catch (error) {
      if (checking.current !== ticket) return
      if (sessionEnded(error)) {
        setSession({
          ...anonymous,
          expired: afterLogin || resuming || error.code === 'SESSION_EXPIRED',
        })
      } else {
        setSession({ ...anonymous, error: safeMessage(error) })
      }
    } finally {
      if (checking.current === ticket) checking.current = null
    }
  }, [])

  useEffect(() => {
    // Defer initial IO so the StrictMode mount probe doesn't issue a second request.
    let active = true
    queueMicrotask(() => {
      if (active) void refreshUser()
    })
    function restored(event) {
      if (event.persisted) void refreshUser()
    }
    window.addEventListener('pageshow', restored)
    return () => {
      active = false
      window.removeEventListener('pageshow', restored)
    }
  }, [refreshUser])

  useEffect(() => {
    if (!session.user) return
    function resume() {
      if (!document.hidden) void refreshUser({ resuming: true })
    }
    document.addEventListener('visibilitychange', resume)
    return () => document.removeEventListener('visibilitychange', resume)
  }, [session.user, refreshUser])

  async function login(credentials) {
    if (mutation.current) return
    mutation.current = true
    try {
      await loginUser(credentials)
    } finally {
      mutation.current = false
    }
    // Django rotates the CSRF secret on login. Verify the actual session
    // before allowing a protected page to render.
    setLogoutError(null)
    await refreshUser({ afterLogin: true })
  }

  async function logout() {
    if (mutation.current) return
    mutation.current = true
    checking.current = null
    setLoggingOut(true)
    setLogoutError(null)
    try {
      await logoutUser()
      setSession(anonymous)
      navigate('/login', { replace: true })
    } catch (error) {
      if (sessionEnded(error)) {
        setSession({ ...anonymous, expired: true })
        navigate('/login', { replace: true })
      } else setLogoutError('Sign-out could not be confirmed. ' + safeMessage(error))
    } finally {
      mutation.current = false
      setLoggingOut(false)
    }
  }

  return (
    <AuthContext.Provider
      value={{
        ...session,
        isAuthenticated: !!session.user,
        expireSession: () => {
          checking.current = null
          setSession({ ...anonymous, expired: true })
          navigate('/login', { replace: true })
        },
        login,
        logout,
        register: registerUser,
        refreshUser,
        loggingOut,
        logoutError,
        dismissLogoutError: () => setLogoutError(null),
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
