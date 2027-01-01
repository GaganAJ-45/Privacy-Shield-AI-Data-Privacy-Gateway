import test from 'node:test'
import assert from 'node:assert/strict'
import { hydrateMessages } from '../src/utils/conversationMessages.js'
const rows = [
  {
    id: 'user-1',
    role: 'user',
    content: '😀 Synthetic message',
    createdAt: '2026-01-01T00:00:00Z',
    requestId: 'request-1',
  },
  {
    id: 'assistant-1',
    role: 'assistant',
    content: '**Synthetic reply**',
    createdAt: '2026-01-01T00:00:01Z',
    requestId: 'request-1',
  },
]
test('restores chronological pairs with exact text and request association', () => {
  const messages = hydrateMessages([...rows].reverse())
  assert.equal(messages[0].content, rows[0].content)
  assert.equal(messages[1].replyTo, messages[0].id)
  assert.ok(messages.every((message) => message.saved))
  assert.equal(messages[0].attempt.requestId, 'request-1')
})
test('never fabricates comparison stages or pipeline diagnostics on refresh', () => {
  const messages = hydrateMessages(rows)
  assert.equal(messages[0].attempt.stages, null)
  assert.equal(messages[1].stages, undefined)
  assert.equal(messages[1].metadata.entitiesDetected, undefined)
  assert.equal(messages[1].metadata.processingTimeMs, undefined)
})
test('older pagination deduplicates stored IDs and preserves live pipeline snapshots and temporary messages', () => {
  const existing = [
    {
      id: 'local-user',
      storedId: 'user-1',
      role: 'user',
      content: rows[0].content,
      attempt: { requestId: 'request-1', stages: [{ stage: 'detection', outcome: 'completed' }] },
    },
    {
      id: 'local-assistant',
      storedId: 'assistant-1',
      role: 'assistant',
      replyTo: 'local-user',
      stages: { final: rows[1].content },
    },
    { id: 'temporary', role: 'user', content: 'Temporary' },
  ]
  const result = hydrateMessages([...rows, ...rows], existing)
  assert.equal(result.length, 3)
  assert.equal(result[0], existing[0])
  assert.equal(result[1], existing[1])
  assert.equal(result[2], existing[2])
})
