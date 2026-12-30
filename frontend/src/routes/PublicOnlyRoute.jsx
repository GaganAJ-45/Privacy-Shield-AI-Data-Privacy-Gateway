import { Navigate, Outlet } from 'react-router-dom'
import useAuth from '../hooks/useAuth'
export default function PublicOnlyRoute() {
  const { isAuthenticated } = useAuth()
  return isAuthenticated ? <Navigate to="/chat" replace /> : <Outlet />
}
