import { Sun, Moon, Monitor } from 'lucide-react'
import useTheme from '../../hooks/useTheme'
const options = { light: Sun, dark: Moon, system: Monitor }
export default function ThemeToggle() {
  const { mode, setMode } = useTheme()
  const Icon = options[mode]
  return (
    <div className="themes" role="group" aria-label="Theme">
      {Object.entries(options).map(([key, SymbolIcon]) => (
        <button
          type="button"
          key={key}
          title={key + ' mode'}
          aria-label={key + ' mode'}
          aria-pressed={mode === key}
          onClick={() => setMode(key)}
        >
          <SymbolIcon size={18} />
        </button>
      ))}
      <Icon aria-hidden="true" className="compact-icon" size={19} />
      <select aria-label="Choose theme" value={mode} onChange={(e) => setMode(e.target.value)}>
        {Object.keys(options).map((key) => (
          <option key={key} value={key}>
            {key[0].toUpperCase() + key.slice(1)}
          </option>
        ))}
      </select>
    </div>
  )
}
