import { ArrowRight } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import Button from '../common/Button'
import Toast from '../common/Toast'
import useAuth from '../../hooks/useAuth'

export default function AuthForm({ registration = false, form, children }) {
  const { expired } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [flash, setFlash] = useState(() =>
    registration
      ? null
      : location.state?.registered === true
        ? { variant: 'success', message: 'Account created successfully. Sign in to continue.' }
        : expired
          ? { variant: 'warning', message: 'Your session expired. Please sign in again.' }
          : null,
  )
  const notice = useRef(null)
  const formRef = useRef(null)
  useEffect(() => {
    if (location.state?.registered) navigate('/login', { replace: true, state: null })
  }, [location.state, navigate])
  useEffect(() => {
    if (!form.failure) return
    const name = Object.keys(form.failure.fields)[0]
    if (name) formRef.current.elements.namedItem(name)?.focus()
    else notice.current?.scrollIntoView({ block: 'nearest' })
  }, [form.failure])
  return (
    <>
      <h1 id="auth-title">{registration ? 'Create your account' : 'Welcome back'}</h1>
      <p className="auth-subtitle">
        {registration
          ? 'Start protecting your sensitive information.'
          : 'Sign in to your Privacy Shield account.'}
      </p>
      {flash && (
        <Toast variant={flash.variant} onDismiss={() => setFlash(null)}>
          <span>{flash.message}</span>
        </Toast>
      )}
      <form
        key={form.revision}
        ref={formRef}
        method="post"
        noValidate
        onSubmit={form.onSubmit}
        onChange={() => setFlash(null)}
        aria-busy={form.loading}
      >
        {children}
        <Button type="submit" loading={form.loading}>
          {registration ? 'Create Account' : 'Sign In'}
          <ArrowRight size={19} aria-hidden="true" />
        </Button>
      </form>
      {form.failure && !Object.keys(form.failure.fields).length && (
        <Toast variant="error" duration={0} onDismiss={form.onDismiss}>
          <span ref={notice}>{form.failure.message}</span>
        </Toast>
      )}
      <p className="auth-switch">
        {registration ? 'Already have an account?' : 'Don’t have an account?'}{' '}
        <Link to={registration ? '/login' : '/register'}>
          {registration ? 'Sign in' : 'Create an account'}
        </Link>
      </p>
    </>
  )
}
