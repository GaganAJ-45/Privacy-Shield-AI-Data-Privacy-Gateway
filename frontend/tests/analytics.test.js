import test from 'node:test'
import assert from 'node:assert/strict'
import { readAnalytics } from '../src/utils/analytics.js'

const summary = {
  period: 'today', timezone: 'UTC', total_requests: 3,
  successful: 1, privacy_blocked: 1, failed: 1, total_detected: 2,
  detection_unavailable: 1, average_duration_ms: 25,
  entity_counts: { EMAIL_ADDRESS: 2 },
  requests_over_time: [{ date: '2026-05-12', requests: 3 }],
}
test('reads actual counts and outcomes without inventing values', () => {
  assert.deepEqual(readAnalytics(summary), summary)
})
test('rejects impossible calendar dates before the chart formatter runs', () => {
  const dated = date => ({ ...summary, requests_over_time: [{ date, requests: 3 }] })
  for (const date of ['2026-99-99', '2026-02-29', '2026-04-31'])
    assert.throws(() => readAnalytics(dated(date)))
  assert.doesNotThrow(() => readAnalytics(dated('2028-02-29')))
})
test('empty measurement keeps unavailable average instead of zero duration', () => {
  const empty = { ...summary, total_requests: 0, successful: 0, privacy_blocked: 0,
    failed: 0, total_detected: 0, detection_unavailable: 0, average_duration_ms: null,
    entity_counts: {}, requests_over_time: [{ date: '2026-05-12', requests: 0 }] }
  assert.equal(readAnalytics(empty).average_duration_ms, null)
})
test('rejects incomplete, negative and inconsistent summaries', () => {
  for (const change of [{ total_requests: 4 }, { failed: -1 }, { entity_counts: { EMAIL_ADDRESS: '2' } },
    { average_duration_ms: Infinity }, { requests_over_time: [] }, { detection_unavailable: 4 }]) {
    assert.throws(() => readAnalytics({ ...summary, ...change }))
  }
  assert.throws(() => readAnalytics(null))
})
