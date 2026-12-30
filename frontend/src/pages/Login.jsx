import { LockKeyhole, Mail } from 'lucide-react'
import Input from '../components/common/Input'
import AuthForm from '../components/auth/AuthForm'
import useAuthForm from '../hooks/useAuthForm'
import { validateLogin } from '../utils/authValidation'
import useAuth from '../hooks/useAuth'

const initial = { email: '', password: '' }
export default function Login() {
  const { login } = useAuth()
  const { bind, form } = useAuthForm(
    initial,
    (values) => ({ errors: validateLogin(values) }),
    login,
  )
  return (
    <AuthForm form={form}>
      <Input
        {...bind('email')}
        type="email"
        icon={Mail}
        label="Email address"
        autoComplete="username"
        placeholder="you@example.com"
      />
      <Input
        {...bind('password')}
        type="password"
        icon={LockKeyhole}
        label="Password"
        autoComplete="current-password"
        placeholder="Enter your password"
      />
    </AuthForm>
  )
}
