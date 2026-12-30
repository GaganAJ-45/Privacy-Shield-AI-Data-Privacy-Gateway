import { UserRound, LockKeyhole, Mail, Phone, CircleCheck } from 'lucide-react'
import Input from '../components/common/Input'
import PasswordStrength from '../components/auth/PasswordStrength'
import Consent from '../components/auth/Consent'
import AuthForm from '../components/auth/AuthForm'
import useAuthForm from '../hooks/useAuthForm'
import { validateRegistration, passwordChecks } from '../utils/registrationValidation'
import useAuth from '../hooks/useAuth'
import { useNavigate } from 'react-router-dom'

const initial = {
  first_name: '',
  last_name: '',
  email: '',
  phone_number: '',
  password: '',
  confirm_password: '',
  terms_accepted: false,
}

function validate(values) {
  const checks = passwordChecks(values)
  return { checks, errors: validateRegistration(values, checks) }
}

export default function Register() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const { bind, form, checks, values } = useAuthForm(initial, validate, register, () =>
    navigate('/login', { replace: true, state: { registered: true } }),
  )
  const password = bind('password')
  const matches = values.password && values.password === values.confirm_password
  return (
    <AuthForm form={form} registration>
      <div className="name-row">
        <Input
          {...bind('first_name')}
          icon={UserRound}
          label="First name"
          autoComplete="given-name"
          placeholder="First name"
        />
        <Input
          {...bind('last_name')}
          icon={UserRound}
          label="Last name"
          autoComplete="family-name"
          placeholder="Last name"
        />
      </div>
      <Input
        {...bind('email')}
        type="email"
        icon={Mail}
        label="Email address"
        autoComplete="email"
        placeholder="you@example.com"
      />
      <Input
        {...bind('phone_number')}
        type="tel"
        icon={Phone}
        label={
          <>
            Phone number <span>(optional)</span>
          </>
        }
        autoComplete="tel"
        placeholder="India or + country code"
      />
      <div>
        <Input
          {...password}
          type="password"
          icon={LockKeyhole}
          label="Password"
          autoComplete="new-password"
          placeholder="Create a password"
          aria-describedby="password-guidance"
        />
        <PasswordStrength
          password={values.password}
          checks={checks}
          expanded={Boolean(values.password || password.error)}
        />
      </div>
      <div>
        <Input
          {...bind('confirm_password')}
          type="password"
          icon={LockKeyhole}
          label="Confirm password"
          autoComplete="new-password"
          placeholder="Re-enter your password"
        />
        {matches && (
          <small className="match" role="status">
            <CircleCheck size={15} />
            Passwords match
          </small>
        )}
      </div>
      <Consent {...bind('terms_accepted')} />
    </AuthForm>
  )
}
