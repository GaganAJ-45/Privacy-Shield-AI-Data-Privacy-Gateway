import api, { ApiError } from './api'
import { initializeCsrf } from './authService'
import { readPipeline } from '../utils/pipeline'
import { conversationData } from './conversationService'
import { readRequestId } from '../utils/pipeline'

const configured = Number(import.meta.env.VITE_PROCESSING_TIMEOUT_MS)
export const processingTimeout =
  Number.isSafeInteger(configured) && configured > 0 ? configured : 90000

export async function processMessage(
  message,
  { signal, onProcessing, saveConversation = false, conversationId = null } = {},
) {
  if (typeof message !== 'string' || !message.trim() || Array.from(message).length > 2000)
    throw new ApiError(400, 'INVALID_INPUT')
  const token = await initializeCsrf({ signal })
  if (signal?.aborted) throw new ApiError(null, 'CANCELLED')
  onProcessing?.()
  // Never replay processing automatically, including after CSRF failure.
  const response = await api.post(
    'process/',
    {
      message,
      ...(saveConversation
        ? {
            save_conversation: true,
            ...(conversationId ? { conversation_id: conversationId } : {}),
          }
        : {}),
    },
    { signal, timeout: processingTimeout, headers: { 'X-CSRFToken': token } },
  )
  const body = response.data,
    data = body?.data
  if (
    response.status !== 200 ||
    body?.success !== true ||
    !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(body.request_id) ||
    typeof data?.response !== 'string' ||
    !data.response.trim() ||
    !Number.isSafeInteger(data.entities_detected) ||
    data.entities_detected < 0 ||
    !Array.isArray(data.entity_types) ||
    !data.entity_types.every(
      (type) => typeof type === 'string' && /^[A-Z][A-Z0-9_]{0,63}$/.test(type),
    ) ||
    !Number.isSafeInteger(data.processing_time_ms) ||
    data.processing_time_ms < 0
  )
    throw new ApiError(502, 'INVALID_RESPONSE')
  let history = null
  if (saveConversation) {
    history = { saved: false }
    if (data.history?.saved === true) {
      if (
        !readRequestId(data.history.user_message_id) ||
        !readRequestId(data.history.assistant_message_id)
      )
        throw new ApiError(502, 'INVALID_RESPONSE')
      history = {
        saved: true,
        conversation: conversationData(data.history.conversation),
        userMessageId: data.history.user_message_id,
        assistantMessageId: data.history.assistant_message_id,
      }
    }
  }
  return {
    history,
    content: data.response,
    pipelineStages: readPipeline(body.pipeline_stages),
    stages: {
      original: message,
      redacted: typeof data.redacted_message === 'string' ? data.redacted_message : null,
      ai: typeof data.ai_response === 'string' ? data.ai_response : null,
      final: data.response,
      spans:
        data.offset_convention === 'unicode_code_points_half_open' &&
        Array.isArray(data.detection_spans)
          ? data.detection_spans.map(
              (span) => span && { start: span.start, end: span.end, entity_type: span.entity_type },
            )
          : null,
    },
    metadata: {
      requestId: body.request_id,
      entitiesDetected: data.entities_detected,
      entityTypes: [...data.entity_types],
      processingTimeMs: data.processing_time_ms,
      entitiesMasked:
        Number.isSafeInteger(data.entities_masked) && data.entities_masked >= 0
          ? data.entities_masked
          : null,
      outcome: data.processing_outcome === 'completed' ? 'completed' : null,
      providerSubmissionAttempted: data.provider_submission_attempted === true,
    },
  }
}
