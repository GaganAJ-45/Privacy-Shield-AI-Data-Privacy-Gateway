import UserMessage from './UserMessage'
import AssistantMessage from './AssistantMessage'
import TypingIndicator from './TypingIndicator'
import ScrollToBottom from './ScrollToBottom'
import useAutoScroll from '../../hooks/useAutoScroll'
import MessageStageTabs from '../privacy/MessageStageTabs'

export default function MessageList({ chat, edit, viewPipeline }) {
  const { viewport, showJump, jump, track } = useAutoScroll(chat.messages)
  return (
    <div className="conversation">
      <div
        className="message-scroll"
        role="log"
        aria-label="Conversation"
        tabIndex={0}
        ref={viewport}
        onScroll={track}
      >
        <div className="message-stack">
          {chat.historyNextPage && (
            <button
              type="button"
              className="history-more"
              disabled={chat.historyLoading || chat.isLoading}
              onClick={chat.loadOlderMessages}
            >
              {chat.historyLoading ? 'Loading older messages...' : 'Load older messages'}
            </button>
          )}
          {chat.historyError && chat.messages.length > 0 && <p role="alert">{chat.historyError}</p>}
          {chat.messages
            .filter((message) => chat.preview || message.role === 'user')
            .map((message) =>
              !chat.preview ? (
                <MessageStageTabs
                  key={`${message.id}-${chat.messages.find((m) => m.replyTo === message.id)?.createdAt || 'pending'}`}
                  user={message}
                  onViewPipeline={() => viewPipeline?.(message.id)}
                  response={chat.messages.find((m) => m.replyTo === message.id)}
                  onEdit={!chat.isLoading && !chat.editingMessageId ? () => edit(message.id) : null}
                  onRetry={
                    !chat.isLoading &&
                    !chat.editingMessageId &&
                    ['failed', 'cancelled'].includes(message.status)
                      ? () => chat.retryMessage(message.id)
                      : null
                  }
                  onRegenerate={
                    !chat.isLoading && !chat.editingMessageId
                      ? () =>
                          chat.regenerateResponse(
                            chat.messages.find((m) => m.replyTo === message.id)?.id,
                          )
                      : null
                  }
                />
              ) : message.role === 'user' ? (
                <UserMessage
                  key={message.id}
                  message={message}
                  onEdit={!chat.isLoading && !chat.editingMessageId ? () => edit(message.id) : null}
                  onRetry={
                    !chat.isLoading &&
                    !chat.editingMessageId &&
                    ['failed', 'cancelled'].includes(message.status)
                      ? () => chat.retryMessage(message.id)
                      : null
                  }
                />
              ) : (
                <AssistantMessage
                  key={message.id}
                  message={message}
                  onRegenerate={
                    !chat.isLoading && !chat.editingMessageId && message.replyTo
                      ? () => chat.regenerateResponse(message.id)
                      : null
                  }
                />
              ),
            )}
          {chat.isLoading && <TypingIndicator preview={chat.preview} />}
        </div>
      </div>
      {showJump && <ScrollToBottom onClick={jump} />}
    </div>
  )
}
