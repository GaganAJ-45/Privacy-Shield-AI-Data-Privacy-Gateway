export const pipelineStages = [
  [
    'detection',
    'Sensitive data detection',
    'Finds potentially sensitive information. Detection may miss details.',
  ],
  [
    'redaction',
    'Redaction',
    'Validates source spans, runs entity matching internally, then replaces detected text with placeholders. Its measured duration includes entity matching.',
  ],
  [
    'entity_matching',
    'Entity matching',
    'Runs inside redaction and groups name references when there is sufficient evidence that they represent the same person.',
  ],
  [
    'privacy_validation',
    'Privacy validation',
    'Re-scans the prepared message and checks detected values and placeholder mappings before provider submission.',
  ],
  [
    'ai_generation',
    'AI response generation',
    'Processes the validated prepared message through the AI provider and checks its generated response.',
  ],
  [
    'restoration',
    'Response restoration',
    'Locally replaces known response placeholders with the corresponding original details.',
  ],
]
export const stageOutcomes = {
  completed: 'Completed',
  failed: 'Failed',
  not_reached: 'Not reached',
  unknown: 'Unknown',
}
export function readPipeline(value) {
  const ids = pipelineStages.map(([id]) => id)
  if (
    !Array.isArray(value) ||
    value.length !== ids.length ||
    !value.every(
      (row) =>
        row &&
        typeof row.stage === 'string' &&
        ids.includes(row.stage) &&
        Object.hasOwn(stageOutcomes, row.outcome) &&
        (row.duration_ms === undefined ||
          (Number.isSafeInteger(row.duration_ms) && row.duration_ms >= 0)),
    ) ||
    new Set(value.map((row) => row.stage)).size !== ids.length
  )
    return null
  return value.map((row) => ({
    stage: row.stage,
    outcome: row.outcome,
    ...(row.duration_ms === undefined ? {} : { duration_ms: row.duration_ms }),
  }))
}
export function readRequestId(value) {
  return typeof value === 'string' && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(value)
    ? value
    : null
}
