import axios from 'axios'

const timeout = Number(import.meta.env.VITE_API_TIMEOUT_MS)
const base = new URL(import.meta.env.VITE_API_BASE_URL || '/api/v1', window.location.origin)
if (base.origin !== window.location.origin) {
  throw new Error('Configure a same-origin API base URL.')
}

export const api = axios.create({
  baseURL: base.pathname,
  timeout: Number.isSafeInteger(timeout) && timeout > 0 ? timeout : 45000,
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
  headers: { Accept: 'application/json' },
  allowAbsoluteUrls: false,
})

// Only local messages cross this boundary. Django identifies registration
// fields by code and intentionally omits serializer messages.
const errors = {
  INVALID_INPUT: ['Check your details and try again.'],
  INVALID_CREDENTIALS: ['Invalid email or password.'],
  AUTHENTICATION_REQUIRED: ['Please sign in to continue.'],
  SESSION_EXPIRED: ['Your session expired. Please sign in again.'],
  CSRF_FAILED: ['Security check failed. Allow cookies and try again.'],
  ACCESS_DENIED: ['Access denied.'],
  REGISTRATION_FAILED: [
    'Unable to create an account with these details. Check your email or try signing in.',
    'email',
  ],
  PASSWORD_MISMATCH: ['The passwords do not match.', 'confirm_password'],
  WEAK_PASSWORD: ['Choose a different password that meets the requirements.', 'password'],
  INVALID_PHONE_NUMBER: ['Enter a valid phone number.', 'phone_number'],
  TERMS_NOT_ACCEPTED: ['Accept the terms and privacy policy to continue.', 'terms_accepted'],
  RATE_LIMITED: ['Too many registration attempts. Please wait a minute and retry.'],
  RATE_LIMIT_EXCEEDED: ['Too many sign-in attempts. Please wait a minute and retry.'],
  INTERNAL_SERVER_ERROR: ['The server could not complete your request. Please try again later.'],
}

export class ApiError extends Error {
  constructor(status, code) {
    const known = typeof code === 'string' && Object.hasOwn(errors, code)
    const fallback =
      {
        400: 'Check your input and try again.',
        401: 'Please sign in to continue.',
        403: 'Access denied. Refresh the page and try again.',
        429: 'Too many requests. Please try again later.',
      }[status] || 'The service is unavailable. Please try again later.'
    const [message, field] = known ? errors[code] : [fallback]
    super(message)
    this.status = status
    this.code = known ? code : null
    this.fields = field ? { [field]: message } : {}
  }
}

export function safeMessage(error) {
  return error instanceof ApiError
    ? error.message
    : 'Unable to complete the request. Please try again.'
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const safe = new ApiError(error.response?.status ?? null, error.response?.data?.error?.code)
    if (!error.response) {
      safe.message = ['ECONNABORTED', 'ETIMEDOUT'].includes(error.code)
        ? 'The request timed out. Check your connection and try again.'
        : 'Cannot reach the server. Check your connection and try again.'
    }
    return Promise.reject(safe)
  },
)

export default api
