// Rehydrate only approved text. Comparison artifacts/diagnostics are unavailable
// after refresh; never infer them from stored content or request identifiers.
export function hydrateMessages(rows, existing = []) {
  const unique = [...new Map(rows.map((row) => [row.id, row])).values()].sort(
    (a, b) => a.createdAt.localeCompare(b.createdAt) || a.id.localeCompare(b.id),
  )
  const prior = new Map(existing.map((message) => [message.storedId || message.id, message]))
  const users = new Map(
    existing
      .filter((message) => message.role === 'user' && message.attempt?.requestId)
      .map((message) => [message.attempt.requestId, message.id]),
  )
  for (const row of unique)
    if (row.role === 'user' && row.requestId)
      users.set(row.requestId, prior.get(row.id)?.id || row.id)
  const hydrated = unique.map(
    (row) =>
      prior.get(row.id) || {
        id: row.id,
        storedId: row.id,
        role: row.role,
        content: row.content,
        createdAt: row.createdAt,
        status: 'completed',
        saved: true,
        ...(row.role === 'user'
          ? {
              attempt: {
                id: row.requestId || row.id,
                status: 'completed',
                stages: null,
                requestId: row.requestId,
              },
            }
          : { replyTo: users.get(row.requestId), metadata: { requestId: row.requestId } }),
      },
  )
  const storedIds = new Set(unique.map((row) => row.id))
  return [
    ...hydrated,
    ...existing.filter((message) => !storedIds.has(message.storedId || message.id)),
  ]
}
