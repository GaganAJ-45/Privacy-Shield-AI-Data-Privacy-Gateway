import { useId, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
export default function Input({ label, type = 'text', error, icon: LeadingIcon, ...props }) {
  const uid = useId()
  const id = props.id ?? uid
  const [visible, setVisible] = useState(false)
  const password = type === 'password'
  const Icon = visible ? EyeOff : Eye
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="control">
        {LeadingIcon && <LeadingIcon className="field-icon" size={18} aria-hidden="true" />}
        <input
          {...props}
          id={id}
          type={password && visible ? 'text' : type}
          aria-invalid={!!error}
          aria-describedby={
            [error && id + '-error', props['aria-describedby']].filter(Boolean).join(' ') ||
            undefined
          }
        />
        {password && (
          <button
            type="button"
            disabled={props.disabled}
            aria-label={
              (visible ? 'Hide ' : 'Show ') +
              (props.name === 'confirm_password' ? 'password confirmation' : 'password')
            }
            aria-controls={id}
            onClick={() => setVisible(!visible)}
          >
            <Icon size={19} />
          </button>
        )}
      </div>
      {error && (
        <small id={id + '-error'} role="alert">
          {error}
        </small>
      )}
    </div>
  )
}
