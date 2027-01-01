import test from 'node:test'
import assert from 'node:assert/strict'
import { pipelineStages, readPipeline, readRequestId } from '../src/utils/pipeline.js'
const success = () =>
  pipelineStages.map(([stage]) => ({ stage, outcome: 'completed', duration_ms: 0 }))
test('keeps observed order and measured zero duration, drops all unapproved fields', () => {
  const rows = success().map((row) => ({
    ...row,
    message: 'PRIVATE',
    placeholder_mapping: { SECRET: 'PRIVATE' },
  }))
  assert.deepEqual(readPipeline(rows), success())
  assert.ok(!JSON.stringify(readPipeline(rows)).includes('PRIVATE'))
})
test('unknown is distinct from not reached and failed', () => {
  const rows = success()
  rows[1].outcome = 'unknown'
  rows[2].outcome = 'failed'
  rows[3] = { stage: rows[3].stage, outcome: 'not_reached' }
  assert.deepEqual(readPipeline(rows), rows)
})
test('rejects missing, duplicate, invented and invalid outcomes or durations', () => {
  for (const value of [
    undefined,
    null,
    {},
    [],
    success().slice(1),
    [success()[0], ...success().slice(0, 5)],
  ])
    assert.equal(readPipeline(value), null)
  for (const change of [
    { stage: 'secret' },
    { outcome: 'cancelled' },
    { outcome: 'toString' },
    { duration_ms: -1 },
    { duration_ms: 1.5 },
    { duration_ms: true },
  ]) {
    const rows = success()
    Object.assign(rows[0], change)
    assert.equal(readPipeline(rows), null)
  }
})
test('only UUID request identities cross the boundary', () => {
  assert.equal(
    readRequestId('6b6f71a5-73ea-45a7-8263-f6e401328a9e'),
    '6b6f71a5-73ea-45a7-8263-f6e401328a9e',
  )
  for (const value of ['private@example.com', null, {}, 'bad\nheader'])
    assert.equal(readRequestId(value), null)
})
