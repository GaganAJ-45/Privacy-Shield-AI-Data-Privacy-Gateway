function isCalendarDay(day) {
  if (typeof day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return false
  const date = new Date(day + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === day
}

// Reject incomplete or inconsistent summaries; never substitute sample data.
export function readAnalytics(value) {
  const integer = (n) => Number.isSafeInteger(n) && n >= 0
  if (
    !value ||
    !['today', '7d', '30d'].includes(value.period) ||
    typeof value.timezone !== 'string' ||
    ![
      'total_requests',
      'successful',
      'privacy_blocked',
      'failed',
      'total_detected',
      'detection_unavailable',
    ].every((key) => integer(value[key])) ||
    value.successful + value.privacy_blocked + value.failed !== value.total_requests ||
    value.detection_unavailable > value.total_requests ||
    !(
      value.average_duration_ms === null ||
      (Number.isFinite(value.average_duration_ms) && value.average_duration_ms >= 0)
    ) ||
    !value.entity_counts ||
    Array.isArray(value.entity_counts) ||
    !Object.entries(value.entity_counts).every(([key, n]) => /^[A-Z_]+$/.test(key) && integer(n)) ||
    Object.values(value.entity_counts).reduce((a, b) => a + b, 0) !== value.total_detected ||
    !Array.isArray(value.requests_over_time) ||
    !value.requests_over_time.every(
      (day) => isCalendarDay(day?.date) && integer(day.requests),
    ) ||
    value.requests_over_time.reduce((sum, day) => sum + day.requests, 0) !== value.total_requests
  )
    throw new Error('Invalid analytics summary')
  return value
}
