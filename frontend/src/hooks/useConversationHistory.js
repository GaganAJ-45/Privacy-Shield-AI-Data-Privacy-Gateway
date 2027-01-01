import { useCallback, useEffect, useRef, useState } from 'react'
import useAuth from './useAuth'
import {
  listConversations,
  renameConversation,
  deleteConversation,
} from '../services/conversationService'
import { safeMessage } from '../services/api'

export default function useConversationHistory(refreshVersion) {
  const [state, setState] = useState({
    items: [],
    loading: true,
    error: null,
    nextPage: null,
    busy: false,
  })
  const read = useRef(null),
    write = useRef(null)
  const { expireSession } = useAuth()
  const handleError = useCallback(
    (error) => {
      if (
        error.status === 401 &&
        ['AUTHENTICATION_REQUIRED', 'SESSION_EXPIRED'].includes(error.code)
      )
        expireSession()
      else setState((previous) => ({ ...previous, error: safeMessage(error) }))
    },
    [expireSession],
  )
  const load = useCallback(
    async (page = 1, append = false) => {
      read.current?.abort()
      const controller = new AbortController()
      read.current = controller
      setState((previous) => ({ ...previous, loading: true, error: null }))
      try {
        const result = await listConversations({ page, signal: controller.signal })
        if (read.current !== controller || controller.signal.aborted) return
        setState((previous) => ({
          ...previous,
          items: [
            ...new Map(
              [...(append ? previous.items : []), ...result.items].map((item) => [item.id, item]),
            ).values(),
          ].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt) || b.id.localeCompare(a.id)),
          nextPage: result.nextPage,
        }))
      } catch (error) {
        if (read.current === controller && !controller.signal.aborted) handleError(error)
      } finally {
        if (read.current === controller) {
          read.current = null
          setState((previous) => ({ ...previous, loading: false }))
        }
      }
    },
    [handleError],
  )
  useEffect(() => {
    let active = true
    queueMicrotask(() => {
      if (active) void load()
    })
    return () => {
      active = false
      read.current?.abort()
      read.current = null
    }
  }, [load, refreshVersion])
  useEffect(
    () => () => {
      write.current?.abort()
      write.current = null
    },
    [],
  )
  async function mutation(operation) {
    if (write.current) return false
    const controller = new AbortController()
    write.current = controller
    setState((previous) => ({ ...previous, busy: true, error: null }))
    try {
      const result = await operation(controller.signal)
      if (write.current !== controller || controller.signal.aborted) return false
      void load()
      return result ?? true
    } catch (error) {
      if (write.current === controller && !controller.signal.aborted) handleError(error)
      return false
    } finally {
      if (write.current === controller) {
        write.current = null
        setState((previous) => ({ ...previous, busy: false }))
      }
    }
  }
  return {
    ...state,
    reload: () => load(),
    loadMore: () => !state.loading && state.nextPage && load(state.nextPage, true),
    rename: (id, title) => mutation((signal) => renameConversation(id, title, { signal })),
    remove: (id) => mutation((signal) => deleteConversation(id, { signal })),
  }
}
