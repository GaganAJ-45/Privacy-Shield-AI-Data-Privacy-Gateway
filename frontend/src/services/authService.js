import api, { ApiError } from './api'

function checked(response, status = 200) {
  if (response.status !== status || response.data?.success !== true)
    throw new ApiError(response.status)
  return response.data
}

export async function initializeCsrf(options = {}) {
  const { csrf_token } = checked(await api.get('auth/csrf/', options))
  if (typeof csrf_token !== 'string' || !csrf_token) throw new ApiError(403, 'CSRF_FAILED')
  return csrf_token
}

async function post(action, payload, status = 200) {
  // Fetch just in time, including after cross-tab cookie changes. Axios also
  // reads Django's current same-origin csrftoken cookie when available.
  for (let attempt = 0; ; attempt++) {
    const token = await initializeCsrf()
    try {
      return checked(
        await api.post('auth/' + action + '/', payload, {
          headers: { [api.defaults.xsrfHeaderName]: token },
        }),
        status,
      )
    } catch (error) {
      if (attempt !== 0 || error.status !== 403 || error.code !== 'CSRF_FAILED') throw error
    }
  }
}

export async function registerUser({
  first_name,
  last_name,
  email,
  phone_number = '',
  password,
  confirm_password,
  terms_accepted,
}) {
  await post(
    'register',
    { first_name, last_name, email, phone_number, password, confirm_password, terms_accepted },
    201,
  )
}

export async function loginUser({ email, password }) {
  await post('login', { email, password })
}

export async function logoutUser() {
  await post('logout', {})
}

export async function getCurrentUser() {
  const { data } = checked(await api.get('auth/me/', { headers: { 'Cache-Control': 'no-cache' } }))
  if (
    !Number.isInteger(data?.id) ||
    typeof data.first_name !== 'string' ||
    typeof data.last_name !== 'string' ||
    typeof data.email !== 'string'
  )
    throw new ApiError(500)
  return data
}
