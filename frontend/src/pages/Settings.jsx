import { Sun, Moon, Monitor, LogOut } from 'lucide-react'
import useAuth from '../hooks/useAuth'
import useTheme from '../hooks/useTheme'
import Button from '../components/common/Button'
import '../styles/settings.css'

const appearances = [
  { value: 'light', label: 'Light', Icon: Sun },
  { value: 'dark', label: 'Dark', Icon: Moon },
  { value: 'system', label: 'System', Icon: Monitor },
]

export default function Settings() {
  const { user, logout, loggingOut } = useAuth()
  const { mode, setMode } = useTheme()
  const name = [user.first_name, user.last_name].filter(Boolean).join(' ') || 'Not provided'

  return (
    <section className="settings-page" aria-labelledby="settings-heading">
      <header>
        <h1 id="settings-heading">Settings</h1>
        <p>Your account, appearance and privacy choices.</p>
      </header>

      <section className="settings-card" aria-labelledby="account-heading">
        <h2 id="account-heading">Account</h2>
        <p>Your signed-in account details are read-only.</p>
        <dl className="settings-account">
          <div>
            <dt>Name</dt>
            <dd>{name}</dd>
          </div>
          <div>
            <dt>Email</dt>
            <dd>{user.email || 'Not provided'}</dd>
          </div>
        </dl>
      </section>

      <section className="settings-card" aria-labelledby="appearance-heading">
        <h2 id="appearance-heading">Appearance</h2>
        <fieldset className="settings-appearance" aria-describedby="appearance-help">
          <legend>Choose a theme</legend>
          <div className="settings-theme-options">
            {appearances.map(({ value, label, Icon }) => (
              <label key={value} data-selected={mode === value}>
                <input
                  type="radio"
                  name="appearance"
                  value={value}
                  checked={mode === value}
                  onChange={() => setMode(value)}
                />
                <Icon size={20} aria-hidden="true" />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <p id="appearance-help">
          Changes apply immediately and are saved in this browser when local storage is available.
          System follows your device’s light or dark appearance, including changes while the page is
          open.
        </p>
      </section>

      <section className="settings-card" aria-labelledby="privacy-heading">
        <h2 id="privacy-heading">Privacy</h2>
        <ul className="settings-privacy">
          <li>
            <strong>Independent requests.</strong> Each AI request uses only the current message.
            Previous messages are not sent to Gemini.
          </li>
          <li>
            <strong>Saving is off by default.</strong> Enable “Save conversation” in AI Chat to
            save subsequent messages and successful final replies under one conversation. You can
            disable it at any time; previously saved messages remain. New chats start with saving
            disabled, and previous messages are never sent to Gemini.
          </li>
          <li>
            <strong>Separate analytics.</strong> Analytics stores detection counts, outcomes and
            timing independently of conversation saving. It does not store message text or AI
            replies.
          </li>
          <li>
            <strong>You control saved chats.</strong> Delete a saved conversation from Recent
            Conversations in the sidebar to remove its stored messages. Deleting a chat does not
            delete its separate analytics counts.
          </li>
        </ul>
      </section>

      <section className="settings-card settings-session" aria-labelledby="session-heading">
        <div>
          <h2 id="session-heading">Session</h2>
          <p>
            Sign out on this browser to clear the current chat, pipeline and analytics from the
            workspace. Saved conversations and recorded analytics remain in your account.
          </p>
          <p>
            Signing out does not guarantee that a request already processing on the server will
            stop.
          </p>
        </div>
        <Button variant="secondary" onClick={logout} loading={loggingOut}>
          <LogOut size={18} aria-hidden="true" />
          {loggingOut ? 'Signing out…' : 'Sign Out'}
        </Button>
      </section>
    </section>
  )
}
