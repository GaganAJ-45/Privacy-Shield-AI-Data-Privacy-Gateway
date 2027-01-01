import { useEffect, useRef, useState } from 'react'
import { processMessage } from '../services/chatService'
import { safeMessage } from '../services/api'
import useAuth from './useAuth'
import { getConversation, getMessages } from '../services/conversationService'
import { hydrateMessages } from '../utils/conversationMessages'

export const messageLimit = 2000
function message(role, content, status) {
  return { id: crypto.randomUUID(), role, content, createdAt: new Date().toISOString(), status }
}
const empty = {
  messages: [],
  draft: '',
  editingMessageId: null,
  savedDraft: '',
  isLoading: false,
  error: null,
  notice: null,
  confirmEdit: false,
  focusVersion: 0,
  saveHistory: false,
  conversationId: null,
  conversationTitle: '',
  historyLoading: false,
  historyError: null,
  historyNextPage: null,
}

export default function useChat(preview) {
  const [state, setState] = useState(empty)
  const request = useRef(null)
  const historyLoad = useRef(null)
  const storedRows = useRef([])
  const [historyVersion, setHistoryVersion] = useState(0)
  const { expireSession } = useAuth()
  const { messages, draft, editingMessageId, isLoading } = state
  const valid = (text) =>
    typeof text === 'string' && !!text.trim() && Array.from(text).length <= messageLimit
  const canSend = valid(draft) && !isLoading && !state.historyLoading
  useEffect(
    () => () => {
      request.current?.controller.abort()
      request.current = null
      historyLoad.current?.abort()
      historyLoad.current = null
      storedRows.current = []
    },
    [],
  )
  function setDraft(text) {
    setState((p) => ({ ...p, draft: text, error: null, notice: null }))
  }
  function editMessage(id) {
    const selected = messages.find((m) => m.id === id && m.role === 'user')
    if (isLoading || !selected) return
    setState({
      ...state,
      editingMessageId: id,
      draft: selected.content,
      savedDraft: editingMessageId ? state.savedDraft : draft,
      error: null,
      notice: null,
    })
  }
  function cancelEdit() {
    if (!isLoading)
      setState({
        ...state,
        editingMessageId: null,
        draft: state.savedDraft,
        savedDraft: '',
        confirmEdit: false,
      })
  }
  function clearConversation() {
    request.current?.controller.abort()
    request.current = null
    historyLoad.current?.abort()
    historyLoad.current = null
    storedRows.current = []
    setState(empty)
  }
  async function loadConversation(id) {
    request.current?.controller.abort()
    request.current = null
    historyLoad.current?.abort()
    const controller = new AbortController()
    historyLoad.current = controller
    storedRows.current = []
    setState({ ...empty, conversationId: id, saveHistory: true, historyLoading: true })
    try {
      const [conversation, page] = await Promise.all([
        getConversation(id, { signal: controller.signal }),
        getMessages(id, { signal: controller.signal }),
      ])
      if (historyLoad.current !== controller || controller.signal.aborted) return
      storedRows.current = page.items
      setState((previous) => ({
        ...previous,
        conversationTitle: conversation.title,
        messages: hydrateMessages(page.items),
        historyNextPage: page.nextPage,
        focusVersion: previous.focusVersion + 1,
      }))
    } catch (error) {
      if (historyLoad.current !== controller || controller.signal.aborted) return
      if (
        error.status === 401 &&
        ['AUTHENTICATION_REQUIRED', 'SESSION_EXPIRED'].includes(error.code)
      ) {
        setState(empty)
        expireSession()
        return
      }
      setState((previous) => ({ ...previous, historyError: safeMessage(error) }))
    } finally {
      if (historyLoad.current === controller) {
        historyLoad.current = null
        setState((previous) => ({ ...previous, historyLoading: false }))
      }
    }
  }
  async function loadOlderMessages() {
    if (historyLoad.current || request.current || !state.historyNextPage || !state.conversationId)
      return
    const controller = new AbortController()
    historyLoad.current = controller
    setState((previous) => ({ ...previous, historyLoading: true, historyError: null }))
    try {
      const page = await getMessages(state.conversationId, {
        page: state.historyNextPage,
        signal: controller.signal,
      })
      if (historyLoad.current !== controller || controller.signal.aborted) return
      storedRows.current = [...storedRows.current, ...page.items]
      setState((previous) => ({
        ...previous,
        messages: hydrateMessages(storedRows.current, previous.messages),
        historyNextPage: page.nextPage,
      }))
    } catch (error) {
      if (historyLoad.current !== controller || controller.signal.aborted) return
      if (
        error.status === 401 &&
        ['AUTHENTICATION_REQUIRED', 'SESSION_EXPIRED'].includes(error.code)
      ) {
        setState(empty)
        expireSession()
        return
      }
      setState((previous) => ({ ...previous, historyError: safeMessage(error) }))
    } finally {
      if (historyLoad.current === controller) {
        historyLoad.current = null
        setState((previous) => ({ ...previous, historyLoading: false }))
      }
    }
  }
  function stopResponse() {
    const job = request.current
    if (!job) return
    job.controller.abort()
    request.current = null
    setState((p) => ({
      ...p,
      isLoading: false,
      messages: p.messages.map((m) =>
        m.id === job.user.id
          ? {
              ...m,
              status: 'cancelled',
              attempt: { ...m.attempt, status: 'cancelled', stages: null, requestId: null },
            }
          : m,
      ),
      draft: job.user.content,
      error: null,
      notice:
        'Stopped waiting. Server or AI processing, including approved saving, may still continue. Refresh history to check.',
      focusVersion: p.focusVersion + 1,
    }))
  }
  async function run(user, base, replaceId = null, saveApproved = false) {
    if (request.current || historyLoad.current || !valid(user.content)) return
    const controller = new AbortController()
    const job = { controller, user }
    const attemptId = crypto.randomUUID()
    request.current = job
    const updateStatus = (status) =>
      setState((p) => ({
        ...p,
        messages: p.messages.map((m) => (m.id === user.id ? { ...m, status } : m)),
      }))
    setState({
      ...empty,
      saveHistory: saveApproved,
      conversationId: state.conversationId,
      conversationTitle: state.conversationTitle,
      historyNextPage: state.historyNextPage,
      messages: base.map((m) =>
        m.id === user.id
          ? {
              ...m,
              status: 'pending',
              error: null,
              attempt: { id: attemptId, status: 'pending', stages: null, requestId: null },
            }
          : m,
      ),
      draft: user.content,
      isLoading: true,
      focusVersion: state.focusVersion,
    })
    try {
      const result = preview
        ? { content: await preview.reply(controller.signal) }
        : await processMessage(user.content, {
            signal: controller.signal,
            saveConversation: saveApproved,
            conversationId: state.conversationId,
            onProcessing: () => {
              if (request.current === job) updateStatus('processing')
            },
          })
      if (request.current !== job || controller.signal.aborted) return
      const answer = {
        ...message('assistant', result.content, 'completed'),
        replyTo: user.id,
        metadata: result.metadata,
        stages: result.stages,
        saved: result.history?.saved === true,
        storedId: result.history?.assistantMessageId,
      }
      setState((p) => {
        const completed = p.messages.map((m) =>
          m.id === user.id
            ? {
                ...m,
                status: 'completed',
                ...(result.history?.saved
                  ? { saved: true, storedId: result.history.userMessageId }
                  : {}),
                attempt: {
                  id: attemptId,
                  status: 'completed',
                  stages: result.pipelineStages,
                  requestId: result.metadata?.requestId,
                },
              }
            : m,
        )
        return {
          ...empty,
          saveHistory: p.saveHistory,
          conversationId: result.history?.saved ? result.history.conversation.id : p.conversationId,
          conversationTitle: result.history?.saved
            ? result.history.conversation.title
            : p.conversationTitle,
          historyNextPage: p.historyNextPage,
          notice:
            result.history && !result.history.saved
              ? 'Your reply is available, but history could not be saved. Keep this tab open. No automatic retry was made.'
              : null,
          messages: replaceId
            ? completed.map((m) => (m.id === replaceId ? { ...answer, id: replaceId } : m))
            : [...completed, answer],
          focusVersion: p.focusVersion + 1,
        }
      })
      if (result.history?.saved) setHistoryVersion((version) => version + 1)
    } catch (error) {
      if (request.current !== job || controller.signal.aborted) return
      if (
        error.status === 401 &&
        ['AUTHENTICATION_REQUIRED', 'SESSION_EXPIRED'].includes(error.code)
      ) {
        setState(empty)
        expireSession()
        return
      }
      setState((p) => ({
        ...p,
        isLoading: false,
        error: safeMessage(error),
        messages: p.messages.map((m) =>
          m.id === user.id
            ? {
                ...m,
                status: 'failed',
                error: safeMessage(error),
                attempt: {
                  id: attemptId,
                  status: 'failed',
                  stages: error.pipelineStages ?? null,
                  requestId: error.requestId ?? null,
                },
              }
            : m,
        ),
        focusVersion: p.focusVersion + 1,
      }))
    } finally {
      if (request.current === job) request.current = null
    }
  }
  function sendMessage(confirmed = false) {
    if (!canSend || request.current) return
    if (editingMessageId) {
      const index = messages.findIndex((m) => m.id === editingMessageId)
      if (index < 0) return
      if (index < messages.length - 1 && !confirmed) {
        setState({ ...state, confirmEdit: true })
        return
      }
      const edited = {
        ...messages[index],
        content: draft,
        edited: true,
        saved: false,
        storedId: null,
      }
      return run(edited, [...messages.slice(0, index), edited], null, state.saveHistory)
    }
    const user = message('user', draft, 'pending')
    return run(user, [...messages, user], null, state.saveHistory)
  }
  function retryMessage(id) {
    if (isLoading || editingMessageId) return
    const user = messages.find((m) => m.id === id && m.role === 'user')
    if (user) return run(user, messages, messages.find((m) => m.replyTo === id)?.id, state.saveHistory)
  }
  function regenerateResponse(id) {
    if (isLoading || editingMessageId) return
    const response = messages.find((m) => m.id === id && m.role === 'assistant')
    const user = messages.find((m) => m.id === response?.replyTo)
    if (
      user &&
      window.confirm(
        'Regenerate this response? This sends the original message as a new AI request.',
      )
    )
      return run(user, messages, response.id, state.saveHistory)
  }
  function loadExample() {
    if (!preview || messages.length || draft) return
    let parent
    const example = preview.example.map(([role, content]) => {
      const item = message(role, content, 'completed')
      if (role === 'user') parent = item.id
      else item.replyTo = parent
      return item
    })
    setState({ ...empty, messages: example })
  }
  return {
    ...state,
    historyVersion,
    loadConversation,
    loadOlderMessages,
    setSaveHistory: (value) =>
      setState((previous) => ({ ...previous, saveHistory: value === true })),
    updateConversationTitle: (id, title) =>
      setState((previous) =>
        previous.conversationId === id ? { ...previous, conversationTitle: title } : previous,
      ),
    canSend,
    preview: !!preview,
    setDraft,
    sendMessage,
    editMessage,
    cancelEdit,
    clearConversation,
    stopResponse,
    retryMessage,
    regenerateResponse,
    loadExample,
    dismiss: () => setState((p) => ({ ...p, error: null, notice: null })),
    cancelConfirmation: () => setState((p) => ({ ...p, confirmEdit: false })),
  }
}
