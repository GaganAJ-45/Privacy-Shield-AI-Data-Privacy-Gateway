import api, { ApiError } from './api'
import { readAnalytics } from '../utils/analytics'

export async function getAnalytics(period, signal) {
  const response = await api.get('analytics/summary/', { params: { period }, signal })
  try {
    if (response.status !== 200 || response.data?.success !== true) throw new Error()
    const data = readAnalytics(response.data.data)
    if (data.period !== period) throw new Error()
    return data
  } catch {
    throw new ApiError(502, 'INVALID_RESPONSE')
  }
}
