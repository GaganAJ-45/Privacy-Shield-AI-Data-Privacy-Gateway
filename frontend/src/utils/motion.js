import { useSyncExternalStore } from 'react'
const preference = window.matchMedia('(prefers-reduced-motion: reduce)')
function subscribe(change) {
  preference.addEventListener('change', change)
  return () => preference.removeEventListener('change', change)
}
export function useMotionAllowed() {
  return useSyncExternalStore(subscribe, () => !preference.matches)
}
const variants = {
  hidden: { opacity: 0, y: 12 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.32, ease: [0.2, 0.8, 0.2, 1] } },
  exit: { opacity: 0, y: 6, transition: { duration: 0.14 } },
}
export function useEntrance() {
  return useMotionAllowed()
    ? { variants, initial: 'hidden', animate: 'visible', exit: 'exit' }
    : { initial: false, animate: { opacity: 1, y: 0, transition: { duration: 0 } } }
}
export const press = {
  whileHover: { y: -2 },
  whileTap: { scale: 0.97 },
  transition: { duration: 0.16 },
}
export const float = {
  y: [0, -7, 0],
  transition: { duration: 5, repeat: Infinity, ease: 'easeInOut' },
}
