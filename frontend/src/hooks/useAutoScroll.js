import { useLayoutEffect, useRef, useState } from 'react'
import { useMotionAllowed } from '../utils/motion'

export default function useAutoScroll(messages) {
  const viewport = useRef(null)
  const following = useRef(true)
  const dimensions = useRef({})
  const [showJump, setShowJump] = useState(false)
  const motion = useMotionAllowed()
  const last = messages.at(-1)
  function jump() {
    following.current = true
    viewport.current.scrollTo({
      top: viewport.current.scrollHeight,
      behavior: motion ? 'smooth' : 'instant',
    })
  }
  function track() {
    const el = viewport.current
    // Chromium can dispatch scroll before ResizeObserver when wrapping text
    // or opening a mobile keyboard. Don't mistake that for reading history.
    const previous = dimensions.current
    if (
      following.current &&
      (previous.width !== el.clientWidth || previous.height !== el.clientHeight)
    )
      return
    following.current = el.scrollHeight - el.clientHeight - el.scrollTop < 64
    setShowJump(!following.current)
  }
  useLayoutEffect(() => {
    const el = viewport.current
    // A newly submitted user message takes priority over an older reading position.
    if (last?.role === 'user') following.current = true
    if (following.current) el.scrollTop = el.scrollHeight
  }, [last?.id, last?.role])
  useLayoutEffect(() => {
    const el = viewport.current
    // Include late Markdown layout, resizing and changes in composer height.
    const observer = new ResizeObserver(() => {
      dimensions.current = { width: el.clientWidth, height: el.clientHeight }
      if (following.current) el.scrollTop = el.scrollHeight
      track()
    })
    observer.observe(el)
    observer.observe(el.firstElementChild)
    return () => observer.disconnect()
  }, [])
  return { viewport, showJump, jump, track }
}
