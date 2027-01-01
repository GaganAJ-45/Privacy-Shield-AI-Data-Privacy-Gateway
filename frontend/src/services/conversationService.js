import api, { ApiError } from './api'
import { initializeCsrf } from './authService'
import { readRequestId } from '../utils/pipeline'

export function conversationData(value) {
  if (
    !value ||
    !readRequestId(value.id) ||
    typeof value.title !== 'string' ||
    !value.title.trim() ||
    Array.from(value.title).length > 120 ||
    !Number.isFinite(Date.parse(value.created_at)) ||
    !Number.isFinite(Date.parse(value.updated_at))
  )
    throw new ApiError(502, 'INVALID_RESPONSE')
  return {
    id: value.id,
    title: value.title,
    createdAt: value.created_at,
    updatedAt: value.updated_at,
  }
}
function messageData(value) {
  if (
    !value ||
    !readRequestId(value.id) ||
    !['user', 'assistant'].includes(value.role) ||
    typeof value.content !== 'string' ||
    !Number.isFinite(Date.parse(value.created_at)) ||
    (value.processing_request_id !== null && !readRequestId(value.processing_request_id))
  )
    throw new ApiError(502, 'INVALID_RESPONSE')
  return {
    id: value.id,
    role: value.role,
    content: value.content,
    createdAt: value.created_at,
    requestId: value.processing_request_id,
  }
}
function checked(response, status = 200) {
  if (response.status !== status || response.data?.success !== true)
    throw new ApiError(response.status, 'INVALID_RESPONSE')
  return response.data.data
}
function pageData(value, page, parse) {
  if (
    !value ||
    !Number.isSafeInteger(value.count) ||
    value.count < 0 ||
    !Array.isArray(value.results) ||
    (value.next !== null && typeof value.next !== 'string')
  )
    throw new ApiError(502, 'INVALID_RESPONSE')
  return {
    items: value.results.map(parse),
    nextPage: value.next ? page + 1 : null,
    count: value.count,
  }
}
function path(id) {
  if (!readRequestId(id)) throw new ApiError(400, 'INVALID_INPUT')
  return `conversations/${id}/`
}
export async function listConversations({ page = 1, signal } = {}) {
  return pageData(
    checked(await api.get('conversations/', { params: { page }, signal })),
    page,
    conversationData,
  )
}
export async function getConversation(id, { signal } = {}) {
  return conversationData(checked(await api.get(path(id), { signal })))
}
export async function getMessages(id, { page = 1, signal } = {}) {
  return pageData(
    checked(await api.get(path(id) + 'messages/', { params: { page }, signal })),
    page,
    messageData,
  )
}
async function mutate(method, url, data, signal) {
  const token = await initializeCsrf({ signal })
  return api.request({ method, url, data, signal, headers: { 'X-CSRFToken': token } })
}
export async function createConversation(title, { signal } = {}) {
  return conversationData(
    checked(await mutate('post', 'conversations/', title ? { title } : {}, signal), 201),
  )
}
export async function renameConversation(id, title, { signal } = {}) {
  return conversationData(checked(await mutate('patch', path(id), { title }, signal)))
}
export async function deleteConversation(id, { signal } = {}) {
  const response = await mutate('delete', path(id), undefined, signal)
  if (response.status !== 204) throw new ApiError(response.status, 'INVALID_RESPONSE')
}
