import { Pencil, Trash2, RefreshCw } from 'lucide-react'
import '../../styles/conversations.css'

export default function ConversationHistory({ history, activeId, onSelect, onRename, onDelete }) {
  return (
    <section className="conversation-history" aria-label="Saved conversations">
      <header>
        <h2>Recent Conversations</h2>
        <button
          type="button"
          onClick={history.reload}
          disabled={history.loading}
          aria-label="Refresh conversation history"
        >
          <RefreshCw size={14} />
        </button>
      </header>
      {history.error && (
        <p role="alert">
          {history.error}
          <button type="button" onClick={history.reload}>
            Retry history
          </button>
        </p>
      )}
      {history.loading && <p role="status">Loading history...</p>}
      {!history.loading && !history.error && !history.items.length && (
        <p className="conversation-history-empty">No saved conversations</p>
      )}
      <ul>
        {history.items.map((item) => (
          <li key={item.id} data-active={item.id === activeId}>
            <button
              type="button"
              className="conversation-open"
              onClick={() => onSelect(item)}
              aria-current={item.id === activeId ? 'true' : undefined}
            >
              <span>{item.title}</span>
              <time dateTime={item.updatedAt}>{new Date(item.updatedAt).toLocaleDateString()}</time>
            </button>
            <button
              type="button"
              disabled={history.busy}
              onClick={() => onRename(item)}
              aria-label="Rename conversation"
              title="Rename conversation"
            >
              <Pencil size={13} />
            </button>
            <button
              type="button"
              disabled={history.busy}
              onClick={() => onDelete(item)}
              aria-label="Delete conversation"
              title="Delete conversation"
            >
              <Trash2 size={13} />
            </button>
          </li>
        ))}
      </ul>
      {history.nextPage && (
        <button
          type="button"
          className="history-more"
          disabled={history.loading}
          onClick={history.loadMore}
        >
          Load more conversations
        </button>
      )}
    </section>
  )
}
