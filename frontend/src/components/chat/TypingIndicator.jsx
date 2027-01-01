import { motion } from 'framer-motion'
import { useMotionAllowed } from '../../utils/motion'
import PrivacyShieldLogo from '../common/PrivacyShieldLogo'
export default function TypingIndicator({ preview }) {
  const animate = useMotionAllowed()
  return (
    <div className="typing" role="status">
      <PrivacyShieldLogo size={30} />
      <span>
        {preview ? 'Preparing a development preview response' : 'Processing your message...'}
      </span>
      {[0, 1, 2].map((i) => (
        <motion.i
          aria-hidden="true"
          key={i}
          animate={animate ? { y: [0, -4, 0], opacity: [0.5, 1, 0.5] } : { y: 0, opacity: 1 }}
          transition={
            animate ? { repeat: Infinity, duration: 0.9, delay: i * 0.14 } : { duration: 0 }
          }
        />
      ))}
    </div>
  )
}
