import { CircleCheck, TriangleAlert, CircleAlert, Info } from 'lucide-react'
const icons = { success: CircleCheck, warning: TriangleAlert, error: CircleAlert, info: Info }
export default function Badge({ variant = 'info', children }) {
  const Icon = icons[variant] ?? Info
  return (
    <span className="badge" data-status={variant}>
      <Icon size={16} aria-hidden="true" />
      {children ?? variant}
    </span>
  )
}
