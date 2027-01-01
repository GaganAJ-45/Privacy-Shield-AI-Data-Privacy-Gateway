import { AnimatePresence, motion } from 'framer-motion'
import { Check, Info } from 'lucide-react'
import { useId, useLayoutEffect, useState } from 'react'
import { useEntrance } from '../../utils/motion'
import WelcomeSection from './WelcomeSection'
import MessageComposer from './MessageComposer'
import SuggestedPrompts from './SuggestedPrompts'
import MessageList from './MessageList'
import Toast from '../common/Toast'
import Modal from '../common/Modal'
import Button from '../common/Button'

function SaveConsent({ chat }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  return (
    <div
      className="history-consent"
      onKeyDown={(event) => {
        if (event.key === 'Escape') setOpen(false)
      }}
    >
      <label>
        <span className="consent-box">
          <input
            type="checkbox"
            checked={chat.saveHistory}
            disabled={chat.isLoading || chat.historyLoading}
            onChange={(event) => chat.setSaveHistory(event.target.checked)}
          />
          <Check size={13} aria-hidden="true" />
        </span>
        Save message &amp; reply
      </label>
      <span
        className="consent-info"
        onPointerEnter={(event) => {
          if (event.pointerType === 'mouse') setOpen(true)
        }}
        onPointerLeave={(event) => {
          if (
            event.pointerType === 'mouse' &&
            !event.currentTarget.contains(document.activeElement)
          )
            setOpen(false)
        }}
      >
        <button
          type="button"
          aria-label="About saving"
          aria-describedby={id}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onClick={() => setOpen(true)}
        >
          <Info size={15} aria-hidden="true" />
        </button>
        <span role="tooltip" id={id} hidden={!open}>
          Saves only this message and its final reply. Previous messages are never sent to AI.
        </span>
      </span>
    </div>
  )
}

export default function ChatContainer({ chat, composer, showPrivacy, viewPipeline }) {
  const active = chat.messages.length > 0
  const entrance = useEntrance()
  function focusAfter(action) {
    action()
    composer.current?.focus({ preventScroll: active })
  }
  useLayoutEffect(() => {
    if (chat.editingMessageId) composer.current?.select()
  }, [chat.editingMessageId, composer])
  useLayoutEffect(() => {
    if (chat.focusVersion && !document.activeElement?.closest('.pipeline-panel[data-open="true"]'))
      composer.current?.focus({ preventScroll: true })
  }, [chat.focusVersion, composer])
  return (
    <div className={active ? 'chat-thread' : 'chat-home'}>
      {import.meta.env.DEV && chat.preview && (
        <div className="preview-strip">
          <strong>Development preview</strong> · Synthetic replies
          {!active && !chat.draft && (
            <button type="button" onClick={chat.loadExample}>
              Load example
            </button>
          )}
        </div>
      )}
      <AnimatePresence mode="popLayout">
        <motion.div
          className={active ? 'thread-body' : 'welcome-group'}
          key={active ? 'messages' : 'welcome'}
          {...entrance}
        >
          {active ? (
            <MessageList chat={chat} edit={chat.editMessage} viewPipeline={viewPipeline} />
          ) : chat.historyLoading ? (
            <p role="status">Loading conversation...</p>
          ) : chat.historyError ? (
            <div role="alert">
              <p>{chat.historyError}</p>
              <Button onClick={() => chat.loadConversation(chat.conversationId)}>
                Retry loading conversation
              </Button>
            </div>
          ) : (
            <>
              <WelcomeSection />
              <SuggestedPrompts onSelect={(prompt) => focusAfter(() => chat.setDraft(prompt))} />
            </>
          )}
        </motion.div>
      </AnimatePresence>
      <div className="composer-dock">
        {!chat.preview && chat.conversationTitle && (
          <p className="conversation-current">{chat.conversationTitle}</p>
        )}
        {!chat.preview && <SaveConsent chat={chat} />}
        {(chat.notice || chat.error) && (
          <Toast variant={chat.error ? 'error' : 'info'} onDismiss={chat.dismiss}>
            <span>{chat.error || chat.notice}</span>
          </Toast>
        )}
        <MessageComposer
          inputRef={composer}
          value={chat.draft}
          onChange={chat.setDraft}
          onSubmit={() => focusAfter(chat.sendMessage)}
          disabled={!chat.canSend}
          loading={chat.isLoading}
          readOnly={chat.historyLoading}
          onStop={chat.stopResponse}
          editing={!!chat.editingMessageId}
          cancelEdit={() => focusAfter(chat.cancelEdit)}
          showPrivacy={showPrivacy}
        />
      </div>
      <Modal
        open={chat.confirmEdit}
        title="Replace this message and later replies?"
        onClose={chat.cancelConfirmation}
      >
        <p className="privacy-copy">
          Submitting this edit clears the selected message’s reply and all later messages, then
          makes a new protected AI request. Saved history is append-only and is not changed by this
          edit. Saving a new exchange requires the checkbox.
        </p>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={chat.cancelConfirmation}>
            Cancel
          </Button>
          <Button onClick={() => chat.sendMessage(true)}>Submit edit</Button>
        </div>
      </Modal>
    </div>
  )
}
