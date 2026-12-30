import { motion } from 'framer-motion'
import { Link } from 'react-router-dom'
import { press, useMotionAllowed } from '../../utils/motion'
import LoadingSpinner from './LoadingSpinner'
const MotionLink = motion.create(Link)
export default function Button({
  to,
  type = 'button',
  disabled = false,
  loading = false,
  variant = 'primary',
  className = '',
  children,
  ...props
}) {
  const inactive = disabled || loading
  const effects = useMotionAllowed() && !inactive ? press : {}
  const shared = {
    ...props,
    ...effects,
    className: 'action ' + variant + ' ' + className,
    'aria-busy': loading,
  }
  if (to && !inactive)
    return (
      <MotionLink {...shared} to={to}>
        {children}
      </MotionLink>
    )
  return (
    <motion.button {...shared} type={type} disabled={inactive}>
      {loading && <LoadingSpinner />}
      {children}
    </motion.button>
  )
}
