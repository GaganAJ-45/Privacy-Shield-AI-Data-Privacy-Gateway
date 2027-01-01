import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronsUpDown, LogOut, Settings } from 'lucide-react'
import useAuth from '../../hooks/useAuth'

export default function UserMenu({ collapsed, closeDrawer }) {
  const { user, logout, loggingOut } = useAuth()
  const [open, setOpen] = useState(false)
  const root = useRef(null)
  const trigger = useRef(null)
  const name = [user.first_name, user.last_name].filter(Boolean).join(' ') || 'My account'
  const initials =
    [user.first_name, user.last_name]
      .map((part) => Array.from(part.trim())[0])
      .join('')
      .toUpperCase() || 'PS'
  useEffect(() => {
    if (!open) return
    function outside(event) {
      if (!root.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [open])
  function dismiss() {
    setOpen(false)
    closeDrawer()
  }
  function keys(event) {
    if (!open) return
    if (event.key === 'Escape') {
      event.preventDefault()
      setOpen(false)
      trigger.current.focus()
    }
    if (['ArrowUp', 'ArrowDown'].includes(event.key)) {
      event.preventDefault()
      const items = Array.from(
        root.current.querySelectorAll('.account-popover a, .account-popover button'),
      )
      const position = items.indexOf(event.target)
      const next =
        event.key === 'ArrowDown' ? position + 1 : position <= 0 ? items.length - 1 : position - 1
      items[next % items.length].focus()
    }
  }
  const avatar = (
    <span className="avatar" aria-hidden="true">
      {initials}
    </span>
  )
  return (
    <div className="account-menu" ref={root} onKeyDown={keys}>
      <button
        ref={trigger}
        className="account-trigger"
        type="button"
        title={collapsed ? 'User menu' : undefined}
        aria-label={'User menu for ' + name}
        aria-expanded={open}
        disabled={loggingOut}
        onClick={() => setOpen(!open)}
      >
        {avatar}
        {!collapsed && (
          <>
            <span className="account-name">{name}</span>
            <ChevronsUpDown size={17} />
          </>
        )}
      </button>
      {open && (
        <div className="account-popover">
          <div className="account-details">
            {avatar}
            <div>
              <strong>{name}</strong>
              <p>{user.email}</p>
            </div>
          </div>
          <Link className="rail-item" to="/settings" onClick={dismiss}>
            <Settings size={18} />
            Settings
          </Link>
          <button
            type="button"
            className="rail-item sign-out"
            onClick={() => {
              dismiss()
              logout()
            }}
            disabled={loggingOut}
          >
            <LogOut size={18} />
            Sign Out
          </button>
        </div>
      )}
    </div>
  )
}
