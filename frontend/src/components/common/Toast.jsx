import { useEffect, useEffectEvent } from 'react'
import { motion } from 'framer-motion'
import { X } from 'lucide-react'
import Badge from './Badge'
import { useEntrance } from '../../utils/motion'
export default function Toast({ variant = 'info', children, onDismiss, duration = 5000 }) {
  const dismiss = useEffectEvent(onDismiss)
  useEffect(() => {
    if (duration <= 0) return
    const timer = setTimeout(() => dismiss(), duration)
    return () => clearTimeout(timer)
  }, [duration, children])
  return (
    <motion.div
      {...useEntrance()}
      role={variant === 'error' ? 'alert' : 'status'}
      className="toast glass"
    >
      <Badge variant={variant} />
      {children}
      <button type="button" aria-label="Dismiss" onClick={onDismiss}>
        <X size={18} />
      </button>
    </motion.div>
  )
}
