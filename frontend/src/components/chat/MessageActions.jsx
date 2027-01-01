import { useState, useEffect } from 'react'
import { Copy, Check, Pencil, RotateCcw, CircleAlert } from 'lucide-react'

export function CopyButton({ text, label = 'message' }) {
  const [result, setResult] = useState(null)
  useEffect(() => {
    if (!result) return
    const timer = setTimeout(() => setResult(null), 2400)
    return () => clearTimeout(timer)
  }, [result])
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setResult('Copied')
    } catch {
      setResult('Copy failed')
    }
  }
  const Icon = result === 'Copied' ? Check : result ? CircleAlert : Copy
  return (
    <button
      type="button"
      className="message-action copy-action"
      title={'Copy ' + label}
      aria-label={'Copy ' + label}
      onClick={copy}
    >
      <Icon size={16} />
      {label === 'code' && !result && <span>Copy code</span>}
      <span role="status" className={result === 'Copy failed' ? 'copy-error' : ''}>
        {result}
      </span>
    </button>
  )
}

export default function MessageActions({
  message,
  onEdit,
  onRegenerate,
  onRetry,
  stageView = false,
  children,
}) {
  const date = new Date(message.createdAt)
  return (
    <footer className="message-actions">
      <time dateTime={message.createdAt}>
        {date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
      </time>
      {message.edited && <span>Edited</span>}
      {message.role === 'user' && (!stageView || message.status !== 'completed') && (
        <span>{message.status}</span>
      )}
      {message.status === 'completed' && <span>{message.saved ? 'Saved' : 'Temporary'}</span>}
      {onRetry && (
        <button type="button" className="message-action" onClick={onRetry}>
          Retry
        </button>
      )}
      {children}
      {!stageView && (
        <CopyButton
          text={message.content}
          label={message.role === 'user' ? 'message' : 'response'}
        />
      )}
      {onEdit && (
        <button
          type="button"
          className="message-action"
          aria-label="Edit message"
          title="Edit message"
          onClick={onEdit}
        >
          <Pencil size={16} />
        </button>
      )}
      {onRegenerate && (
        <button
          type="button"
          className="message-action"
          aria-label="Regenerate response"
          title="Regenerate response — new AI request"
          onClick={onRegenerate}
        >
          <RotateCcw size={16} />
        </button>
      )}
    </footer>
  )
}
