import { Outlet } from 'react-router-dom'
import Button from '../components/common/Button'
import LoadingSpinner from '../components/common/LoadingSpinner'
import GlassCard from '../components/common/GlassCard'
import useAuth from '../hooks/useAuth'

export default function SessionGate({ children }) {
  const { isLoading, error, refreshUser } = useAuth()
  if (isLoading)
    return (
      <div className="flex items-center justify-center gap-3">
        <LoadingSpinner />
        Checking your session…
      </div>
    )
  if (error)
    return (
      <GlassCard className="placeholder text-center">
        <h1>Session unavailable</h1>
        <p role="alert">{error}</p>
        <Button onClick={() => refreshUser()}>Try again</Button>
      </GlassCard>
    )
  return children ?? <Outlet />
}
