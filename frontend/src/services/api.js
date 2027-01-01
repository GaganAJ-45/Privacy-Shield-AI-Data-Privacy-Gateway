import axios from 'axios'
import { readPipeline, readRequestId } from '../utils/pipeline'

const timeout = Number(import.meta.env.VITE_API_TIMEOUT_MS)
const configuredBase = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const configuredUrl = new URL(configuredBase, window.location.origin)
const apiPath = configuredUrl.pathname === '/' ? '/api/v1' : configuredUrl.pathname.replace(/\/$/, '')
// Compose serves the browser shell and API through the frontend proxy. An
// absolute backend value remains useful for tooling, while browser requests
// stay same-origin so Django cookies and CSRF protection work correctly.
const base = new URL(apiPath, configuredUrl.origin)
const browserBase = base.origin === window.location.origin ? base : new URL('/api/v1', window.location.origin)

export const api = axios.create({
  baseURL: browserBase.pathname,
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
  INVALID_RESPONSE: ['The server returned an incomplete response. Please try again.'],
  CANCELLED: ['Stopped waiting. Server processing may still continue.'],
  DETECTION_FAILED: [
    'Privacy detection failed. Your message was blocked. Review it before retrying.',
  ],
  ENTITY_MATCHING_FAILED: [
    'Identity matching failed. Your message was blocked. Review it before retrying.',
  ],
  REDACTION_FAILED: ['Masking failed. Your message was blocked. Review it before retrying.'],
  PRIVACY_CHECK_FAILED: [
    'Privacy validation failed. Your message was blocked. Review it before retrying.',
  ],
  RESTORATION_FAILED: ['The response could not be restored safely. Please try again.'],
  AI_PROVIDER_FAILED: ['The AI provider could not complete the request. Please try again later.'],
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
  RATE_LIMIT_EXCEEDED: ['Too many requests. Please wait a minute and retry.'],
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
    if (code === 'AI_PROVIDER_FAILED') {
      if (status === 429)
        this.message =
          'AI usage or quota limit reached. Wait before retrying, or ask the administrator to check quota.'
      if (status === 503)
        this.message =
          'AI is unavailable. Try later or ask the administrator to check provider configuration and access.'
    }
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
    if (error.code === 'ERR_CANCELED') return Promise.reject(new ApiError(null, 'CANCELLED'))
    const safe = new ApiError(error.response?.status ?? null, error.response?.data?.error?.code)
    safe.pipelineStages = readPipeline(error.response?.data?.pipeline_stages)
    safe.requestId = readRequestId(error.response?.data?.request_id)
    if (!error.response) {
      safe.message = ['ECONNABORTED', 'ETIMEDOUT'].includes(error.code)
        ? 'The request timed out. Check your connection and try again.'
        : 'Cannot reach the server. Check your connection and try again.'
    }
    return Promise.reject(safe)
  },
)

export default api
