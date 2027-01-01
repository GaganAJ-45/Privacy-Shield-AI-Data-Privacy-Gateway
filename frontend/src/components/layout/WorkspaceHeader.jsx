import { Menu, ShieldCheck } from 'lucide-react'
import ThemeToggle from '../common/ThemeToggle'
import { appName } from '../../constants/app'

export default function WorkspaceHeader({ openDrawer, showPrivacy }) {
  return (
    <header className="workspace-header">
      <button
        type="button"
        className="icon-button drawer-toggle"
        aria-label="Open sidebar"
        aria-haspopup="dialog"
        onClick={openDrawer}
      >
        <Menu size={22} />
      </button>
      <strong>
        {appName} <span>AI</span>
      </strong>
      <button
        type="button"
        className="privacy-info"
        onClick={showPrivacy}
        aria-label="Privacy information"
        aria-haspopup="dialog"
      >
        <ShieldCheck size={18} />
        <span>Privacy info</span>
      </button>
      <ThemeToggle />
    </header>
  )
}
