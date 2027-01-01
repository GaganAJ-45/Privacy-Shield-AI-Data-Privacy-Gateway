import { Navigate, Outlet } from 'react-router-dom'
import useAuth from '../hooks/useAuth'
export default function ProtectedRoute({ children }) {
  const { isAuthenticated } = useAuth()
  return isAuthenticated ? (children ?? <Outlet />) : <Navigate to="/login" replace />
}
