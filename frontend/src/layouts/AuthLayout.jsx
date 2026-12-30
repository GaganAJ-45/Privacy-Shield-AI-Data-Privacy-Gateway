import { Outlet } from 'react-router-dom'
import { ScanSearch, EyeOff, Undo2 } from 'lucide-react'
import PrivacyShieldLogo from '../components/common/PrivacyShieldLogo'
import GlassCard from '../components/common/GlassCard'

const highlights = [
  [ScanSearch, 'Sensitive data detection'],
  [EyeOff, 'Automatic redaction'],
  [Undo2, 'Local response restoration'],
]

export default function AuthLayout() {
  return (
    <div className="auth-layout">
      <aside className="privacy-intro" aria-labelledby="privacy-heading">
        <PrivacyShieldLogo animated size="var(--auth-shield)" />
        <h2 id="privacy-heading">
          Your data. <span>Your control.</span>
        </h2>
        <p>
          Privacy Shield hides sensitive details before your message reaches AI, then restores them
          locally in the reply.
        </p>
        <ul>
          {highlights.map(([Icon, label]) => (
            <li key={label}>
              <span>
                <Icon size={18} aria-hidden="true" />
              </span>
              {label}
            </li>
          ))}
        </ul>
      </aside>
      <GlassCard className="auth-card" aria-labelledby="auth-title">
        <Outlet />
      </GlassCard>
    </div>
  )
}
