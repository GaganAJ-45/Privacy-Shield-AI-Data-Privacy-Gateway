import { Circle, CircleCheck } from 'lucide-react'
const levels = ['Weak', 'Fair', 'Good', 'Strong']

// Advisory only. Neither length beyond eight nor character variety is required.
function strength(value, checks) {
  if (!value) return 0
  if (checks.some((check) => !check.met) || new Set(value).size < 4) return 1
  const length = [...value].length
  const variety = [/\p{L}/u, /\p{N}/u, /[^\p{L}\p{N}]/u].filter((pattern) =>
    pattern.test(value),
  ).length
  if (length >= 16 || (length >= 12 && variety === 3)) return 4
  return length >= 12 || variety >= 2 ? 3 : 2
}

export default function PasswordStrength({ password, checks, expanded }) {
  const score = strength(password, checks)
  return (
    <div className="strength" id="password-guidance" data-score={score}>
      <div className="strength-line">
        <div className="strength-bars" aria-hidden="true">
          {levels.map((level, index) => (
            <i key={level} className={index < score ? 'filled' : ''} />
          ))}
        </div>
        <span aria-live="polite">
          {score ? (
            <>
              <span className="sr-only">Password strength </span>
              {levels[score - 1]}
            </>
          ) : (
            'Password strength'
          )}
        </span>
      </div>
      <ul aria-label="Password requirements" data-expanded={expanded}>
        {checks.map(({ label, met }) => {
          const passed = Boolean(password) && met
          const Icon = passed ? CircleCheck : Circle
          return (
            <li key={label} data-met={passed}>
              <Icon size={14} aria-hidden="true" />
              <span className="sr-only">{passed ? 'Met' : 'Required'}</span>
              {label}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
