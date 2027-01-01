// Metadata snapshots only. Insertion order tracks new attempts, including retries
// of older messages; completion of an earlier attempt never reorders requests.
export function collectPipelineRequests(previous, messages) {
  const users = messages.filter((message) => message.role === 'user')
  const valid = new Set(users.map((message) => message.id))
  const requests = previous.filter((request) => valid.has(request.messageId))
  for (const [index, user] of users.entries()) {
    if (!user.attempt?.id) continue
    const row = {
      id: user.attempt.id,
      messageId: user.id,
      messageNumber: index + 1,
      attempt: user.attempt,
      hasPreviousResult: messages.some((message) => message.replyTo === user.id),
      error: user.error || null,
    }
    const existing = requests.findIndex((request) => request.id === row.id)
    if (existing < 0) requests.push(row)
    else requests[existing] = row
  }
  return requests
}
