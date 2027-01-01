import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import {
  MessageSquare,
  LayoutDashboard,
  Settings,
  Plus,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react'
import PrivacyShieldLogo from '../common/PrivacyShieldLogo'
import UserMenu from './UserMenu'
import { appName } from '../../constants/app'
import ConversationHistory from './ConversationHistory'

const links = [
  ['/chat', 'AI Chat', MessageSquare],
  ['/dashboard', 'Dashboard', LayoutDashboard],
  ['/settings', 'Settings', Settings],
]
const key = 'privacy-shield-sidebar'
function preference() {
  try {
    const saved = localStorage.getItem(key)
    if (saved === 'collapsed' || saved === 'expanded') return saved
  } catch {
    /* Storage is optional. */
  }
  return null
}

function Contents({
  collapsed,
  toggle,
  newChat,
  close,
  mobile = false,
  history,
  activeId,
  onSelect,
  onRename,
  onDelete,
}) {
  const Toggle = mobile ? X : collapsed ? PanelLeftOpen : PanelLeftClose
  const action = mobile ? 'Close sidebar' : collapsed ? 'Expand sidebar' : 'Collapse sidebar'
  return (
    <>
      <div className="sidebar-top">
        {!collapsed && (
          <Link className="brand" to="/" aria-label="Privacy Shield home">
            <PrivacyShieldLogo size={32} />
            {appName}
          </Link>
        )}
        <button
          type="button"
          className="icon-button"
          aria-label={action}
          title={action}
          onClick={toggle}
        >
          <Toggle size={20} />
        </button>
      </div>
      <button
        className="rail-item new-chat"
        aria-label="New Chat"
        title={collapsed ? 'New Chat' : undefined}
        onClick={newChat}
      >
        <Plus size={20} />
        {!collapsed && 'New Chat'}
      </button>
      <nav aria-label="Workspace">
        {links.map(([to, label, Icon]) => (
          <NavLink
            key={to}
            className="rail-item"
            aria-label={label}
            title={collapsed ? label : undefined}
            to={to}
            onClick={close}
          >
            <Icon size={19} />
            {!collapsed && label}
          </NavLink>
        ))}
      </nav>
      {!collapsed && (
        <ConversationHistory
          history={history}
          activeId={activeId}
          onSelect={onSelect}
          onRename={onRename}
          onDelete={onDelete}
        />
      )}
      <UserMenu collapsed={collapsed} closeDrawer={close} />
    </>
  )
}

export default function Sidebar({
  open,
  close,
  newChat,
  history,
  activeId,
  onSelect,
  onRename,
  onDelete,
}) {
  const [saved, setSaved] = useState(preference)
  const [tablet, setTablet] = useState(() => matchMedia('(max-width: 1050px)').matches)
  const collapsed = saved ? saved === 'collapsed' : tablet
  const dialog = useRef(null)
  useEffect(() => {
    const query = matchMedia('(max-width: 1050px)')
    function update() {
      setTablet(query.matches)
    }
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])
  useLayoutEffect(() => {
    if (!open) return
    const drawer = dialog.current
    drawer.showModal()
    return () => drawer.close()
  }, [open])
  useEffect(() => {
    if (!open) return
    const desktop = matchMedia('(min-width: 701px)')
    desktop.addEventListener('change', close)
    return () => desktop.removeEventListener('change', close)
  }, [open, close])
  function toggle() {
    const next = collapsed ? 'expanded' : 'collapsed'
    setSaved(next)
    try {
      localStorage.setItem(key, next)
    } catch {
      /* Continue in memory. */
    }
  }
  return (
    <>
      <aside className="sidebar desktop-rail" data-collapsed={collapsed}>
        <Contents
          collapsed={collapsed}
          toggle={toggle}
          newChat={newChat}
          close={close}
          history={history}
          activeId={activeId}
          onSelect={onSelect}
          onRename={onRename}
          onDelete={onDelete}
        />
      </aside>
      <dialog
        className="side-drawer"
        ref={dialog}
        aria-label="Workspace sidebar"
        onCancel={(event) => {
          event.preventDefault()
          close()
        }}
        onClick={(event) => {
          if (event.target === event.currentTarget) close()
        }}
      >
        {open && (
          <aside className="sidebar">
            <Contents
              mobile
              toggle={close}
              close={close}
              newChat={newChat}
              history={history}
              activeId={activeId}
              onSelect={onSelect}
              onRename={onRename}
              onDelete={onDelete}
            />
          </aside>
        )}
      </dialog>
    </>
  )
}
