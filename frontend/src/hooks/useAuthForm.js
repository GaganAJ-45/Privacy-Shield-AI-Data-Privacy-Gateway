import { useState, useRef } from 'react'
import { ApiError, safeMessage } from '../services/api'

// Field order in the validator follows DOM order, including consent.
export default function useAuthForm(initial, validate, submit, onSuccess) {
  const [values, setValues] = useState(initial)
  const [touched, setTouched] = useState({})
  const [submitted, setSubmitted] = useState(false)
  const [failure, setFailure] = useState(null)
  const [loading, setLoading] = useState(false)
  const [revision, setRevision] = useState(0)
  const pending = useRef(false)
  const { errors, checks } = validate(values)

  function bind(name) {
    const checkbox = typeof values[name] === 'boolean'
    return {
      name,
      required: name !== 'phone_number',
      disabled: loading,
      ...(checkbox ? { checked: values[name] } : { value: values[name] }),
      error: failure?.fields[name] || (submitted || touched[name] ? errors[name] : undefined),
      onChange: ({ target }) => {
        const value = checkbox ? target.checked : target.value
        setValues((previous) => ({ ...previous, [name]: value }))
        setFailure(null)
      },
      onBlur: () => setTouched((previous) => ({ ...previous, [name]: true })),
    }
  }
  async function onSubmit(event) {
    event.preventDefault()
    if (pending.current) return
    const form = event.currentTarget
    const invalid = Object.keys(errors).find((name) => errors[name])
    if (invalid) {
      setSubmitted(true)
      form.elements.namedItem(invalid).focus()
      return
    }
    pending.current = true
    setLoading(true)
    setFailure(null)
    try {
      await submit(values)
      setValues(initial)
      if (form.isConnected) onSuccess?.()
    } catch (error) {
      const fields = error instanceof ApiError ? error.fields : {}
      setFailure({ fields, message: safeMessage(error) })
      setValues((previous) => ({
        ...previous,
        password: '',
        ...('confirm_password' in initial ? { confirm_password: '' } : {}),
      }))
      setSubmitted(false)
      setTouched({})
      // Remount password controls in their masked state.
      setRevision((previous) => previous + 1)
    } finally {
      pending.current = false
      setLoading(false)
    }
  }
  return {
    values,
    checks,
    bind,
    form: { onSubmit, revision, loading, failure, onDismiss: () => setFailure(null) },
  }
}
