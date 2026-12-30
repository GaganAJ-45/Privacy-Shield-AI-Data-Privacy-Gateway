import { useId, useLayoutEffect, useRef } from 'react'
import { X } from 'lucide-react'
import { motion } from 'framer-motion'
import { useEntrance } from '../../utils/motion'
export default function Modal({ open, title, children, onClose, dismissOnBackdrop = true }) {
  const ref = useRef(null)
  const id = useId()
  const entrance = useEntrance()
  useLayoutEffect(() => {
    if (!open) return
    const dialog = ref.current
    // Native modal dialogs contain tab focus and restore it on close.
    dialog.showModal()
    return () => dialog.close()
  }, [open])
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => {
        if (dismissOnBackdrop && e.target === e.currentTarget) onClose()
      }}
    >
      {open && (
        <motion.div className="glass" {...entrance}>
          <div className="flex items-center justify-between">
            <h2 id={id}>{title}</h2>
            <button className="modal-close" type="button" onClick={onClose} aria-label="Close">
              <X size={20} />
            </button>
          </div>
          {children}
        </motion.div>
      )}
    </dialog>
  )
}
