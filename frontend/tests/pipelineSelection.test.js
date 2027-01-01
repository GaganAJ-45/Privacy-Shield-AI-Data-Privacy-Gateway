import test from 'node:test'
import assert from 'node:assert/strict'
import { collectPipelineRequests } from '../src/utils/pipelineSelection.js'
const user = (id, attempt, status = 'pending') => ({
  id,
  role: 'user',
  attempt: { id: attempt, status, stages: null },
})
test('new requests and retries follow insertion order, not message position', () => {
  const first = collectPipelineRequests([], [user('one', 'a'), user('two', 'b')])
  const retry = collectPipelineRequests(first, [user('one', 'c'), user('two', 'b')])
  assert.deepEqual(
    retry.map((row) => row.id),
    ['a', 'b', 'c'],
  )
  assert.equal(first.length, 2)
})
test('completion updates its snapshot without replacing an explicitly selected earlier request', () => {
  const initial = collectPipelineRequests([], [user('one', 'a'), user('two', 'b')])
  const completed = collectPipelineRequests(initial, [
    user('one', 'a', 'completed'),
    user('two', 'b'),
  ])
  assert.equal(completed.find((row) => row.id === 'a').attempt.status, 'completed')
  assert.equal(completed.at(-1).id, 'b')
})
test('removed messages and New Chat discard request metadata', () => {
  const initial = collectPipelineRequests([], [user('one', 'a'), user('two', 'b')])
  assert.deepEqual(
    collectPipelineRequests(initial, [user('one', 'a')]).map((row) => row.id),
    ['a'],
  )
  assert.deepEqual(collectPipelineRequests(initial, []), [])
})
test('snapshots contain no original message text or response bodies', () => {
  const message = { ...user('one', 'a'), content: 'SYNTHETIC_SECRET' }
  const snapshot = collectPipelineRequests(
    [],
    [message, { role: 'assistant', replyTo: 'one', content: 'SYNTHETIC_SECRET' }],
  )
  assert.ok(!JSON.stringify(snapshot).includes('SYNTHETIC_SECRET'))
  assert.equal(snapshot[0].hasPreviousResult, true)
})
