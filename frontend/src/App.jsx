import AppRoutes from './routes/AppRoutes'
import ThemeProvider from './context/ThemeContext'
import useAuth from './hooks/useAuth'
import Toast from './components/common/Toast'

export default function App() {
  const { isAuthenticated, logoutError, dismissLogoutError } = useAuth()
  return (
    <ThemeProvider>
      {logoutError && isAuthenticated && (
        <div className="logout-error">
          <Toast variant="error" duration={0} onDismiss={dismissLogoutError}>
            <span>{logoutError}</span>
          </Toast>
        </div>
      )}
      <AppRoutes />
    </ThemeProvider>
  )
}
