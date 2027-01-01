import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import Sidebar from '../components/layout/Sidebar'
import WorkspaceHeader from '../components/layout/WorkspaceHeader'
import AnimatedBackground from '../components/layout/AnimatedBackground'
import Modal from '../components/common/Modal'
import Button from '../components/common/Button'
import SessionGate from '../routes/SessionGate'
import ProtectedRoute from '../routes/ProtectedRoute'
import useAuth from '../hooks/useAuth'
import useChat from '../hooks/useChat'
import useConversationHistory from '../hooks/useConversationHistory'
import PipelinePanel from '../components/privacy/PipelinePanel'
import { useEntrance } from '../utils/motion'

const Background = memo(AnimatedBackground)

// Preserve memory during a same-account session check. A new identity or
// logout replaces the keyed component and discards the entire conversation.
export default function WorkspaceLayout({ preview }) {
  const { user, isLoading } = useAuth()
  const [owner, setOwner] = useState(user?.id)
  if (!isLoading && owner !== user?.id) setOwner(user?.id)
  return <WorkspaceSession key={owner} preview={preview} />
}

function WorkspaceSession({ preview }) {
  const chat = useChat(preview)
  return (
    <div className="workspace">
      <SessionGate>
        <ProtectedRoute>
          <WorkspaceFrame chat={chat} />
        </ProtectedRoute>
      </SessionGate>
    </div>
  )
}

function WorkspaceFrame({ chat }) {
  const history = useConversationHistory(chat.historyVersion)
  const { pathname } = useLocation()
  const dashboard = /^\/dashboard\/?$/i.test(pathname)
  const navigate = useNavigate()
  const composer = useRef(null)
  const pipelinePanel = useRef(null)
  const currentConversation = useRef(chat.conversationId)
  useLayoutEffect(() => {
    currentConversation.current = chat.conversationId
  }, [chat.conversationId])
  const [drawer, setDrawer] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [privacy, setPrivacy] = useState(false)
  const [revision, setRevision] = useState(0)
  const focusPending = useRef(false)
  const entrance = useEntrance()
  useEffect(() => {
    if (!focusPending.current || !composer.current) return
    focusPending.current = false
    composer.current.focus()
  }, [pathname, revision])

  function reset() {
    setConfirm(false)
    chat.clearConversation()
    focusPending.current = true
    setRevision((n) => n + 1)
    navigate('/chat', { replace: pathname === '/chat' })
  }
  function newChat() {
    setDrawer(false)
    if (chat.draft.length || chat.messages.length) setConfirm(true)
    else reset()
  }
  function selectConversation(item) {
    if (
      (chat.draft || chat.isLoading || chat.messages.some((message) => !message.saved)) &&
      !window.confirm(
        'Open this saved conversation? Temporary messages and drafts in this workspace will be replaced. Approved processing and saving may still finish on the server.',
      )
    )
      return
    setDrawer(false)
    setRevision((value) => value + 1)
    navigate('/chat')
    void chat.loadConversation(item.id)
  }
  async function renameConversation(item) {
    const title = window.prompt(
      'Rename conversation (up to 120 characters). Titles are stored in your history.',
      item.title,
    )
    if (title === null) return
    const updated = await history.rename(item.id, title)
    if (updated) chat.updateConversationTitle(item.id, updated.title)
  }
  async function deleteConversation(item) {
    if (
      !window.confirm(
        'Permanently delete this saved conversation and all its stored messages? This cannot be undone.',
      )
    )
      return
    const deleted = await history.remove(item.id)
    if (deleted && currentConversation.current === item.id) reset()
  }
  return (
    <div className="workspace-frame">
      <Sidebar
        open={drawer}
        close={() => setDrawer(false)}
        newChat={newChat}
        history={history}
        activeId={chat.conversationId}
        onSelect={selectConversation}
        onRename={renameConversation}
        onDelete={deleteConversation}
      />
      <div className="workspace-body" data-dashboard={dashboard}>
        <Background />
        <WorkspaceHeader openDrawer={() => setDrawer(true)} showPrivacy={() => setPrivacy(true)} />
        <div className="workspace-stage">
          {!dashboard && <div className="pipeline-rail" aria-hidden="true" />}
          <main className="work-main">
            <motion.div className="work-page page" key={pathname + revision} {...entrance}>
              <Outlet
                context={{
                  chat,
                  composer,
                  showPrivacy: () => setPrivacy(true),
                  viewPipeline: (id) => pipelinePanel.current?.selectMessage(id),
                }}
              />
            </motion.div>
          </main>
          {!dashboard && (
            <PipelinePanel key={revision} ref={pipelinePanel} messages={chat.messages} />
          )}
        </div>
      </div>
      <Modal open={privacy} title="How privacy protection works" onClose={() => setPrivacy(false)}>
        <div className="privacy-copy">
          <p>Your message is sent to the Privacy Shield server for processing.</p>
          <ol>
            <li>
              Privacy Shield detects sensitive details on the local server and replaces them with
              placeholders.
            </li>
            <li>Only the masked message is sent to the AI provider after privacy checks pass.</li>
            <li>The server restores recognized placeholders in the reply locally.</li>
          </ol>
          <p>
            Detection can miss details. Avoid entering secrets or information you do not have
            permission to share.
          </p>
        </div>
      </Modal>
      <Modal open={confirm} title="Start a new chat?" onClose={() => setConfirm(false)}>
        <p className="privacy-copy">
          {chat.messages.length
            ? 'This conversation and its draft will be cleared.'
            : 'Your current draft will be discarded.'}
        </p>
        <p className="privacy-copy">
          Saved conversations remain in history. A new chat starts with saving off. Approved
          requests may still finish on the server.
        </p>
        <div className="flex flex-wrap gap-2 justify-end">
          <Button variant="secondary" onClick={() => setConfirm(false)}>
            Cancel
          </Button>
          <Button onClick={reset}>
            {chat.messages.length ? 'Clear conversation' : 'Discard draft'}
          </Button>
        </div>
      </Modal>
    </div>
  )
}
