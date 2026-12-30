import GlassCard from '../components/common/GlassCard'
import useAuth from '../hooks/useAuth'

export default function Workspace() {
  const { user } = useAuth()
  const initials = [user.first_name, user.last_name]
    .map((name) => Array.from(name.trim())[0])
    .join('')
    .toUpperCase()
  return (
    <GlassCard className="placeholder workspace text-center" aria-labelledby="workspace-heading">
      <div className="avatar" aria-hidden="true">
        {initials || 'PS'}
      </div>
      <h1 id="workspace-heading">Welcome{user.first_name ? ', ' + user.first_name : ''}!</h1>
      <p>Your AI workspace is coming soon.</p>
    </GlassCard>
  )
}
