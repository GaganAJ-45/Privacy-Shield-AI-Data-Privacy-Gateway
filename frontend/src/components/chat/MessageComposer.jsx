import { useLayoutEffect } from 'react'
import { ArrowUp, LockKeyhole, Check, Square } from 'lucide-react'
import { messageLimit as limit } from '../../hooks/useChat'

function resize(input) {
  input.style.height = 'auto'
  input.style.height = input.scrollHeight + 'px'
}

export default function MessageComposer({
  inputRef,
  value,
  onChange,
  onSubmit,
  showPrivacy,
  disabled,
  loading,
  editing,
  cancelEdit,
  onStop,
  readOnly = false,
}) {
  const count = Array.from(value).length
  const over = count > limit
  useLayoutEffect(() => {
    resize(inputRef.current)
  }, [value, inputRef])
  useLayoutEffect(() => {
    const input = inputRef.current
    function adjust() {
      resize(input)
      if (document.activeElement === input) {
        input.parentElement.scrollIntoView({ block: 'nearest' })
      }
    }
    const observer = new ResizeObserver(adjust)
    observer.observe(input.parentElement)
    window.visualViewport?.addEventListener('resize', adjust)
    return () => {
      observer.disconnect()
      window.visualViewport?.removeEventListener('resize', adjust)
    }
  }, [inputRef])
  function keyDown(event) {
    if (event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) return
    if (editing && event.key === 'Escape') {
      event.preventDefault()
      cancelEdit()
      return
    }
    if (event.key !== 'Enter' || event.shiftKey) return
    event.preventDefault()
    if (!disabled && !event.repeat) onSubmit()
  }
  return (
    <div className="composer" aria-busy={loading}>
      {editing && (
        <div className="edit-mode">
          <span>Editing message</span>
          <button type="button" onClick={cancelEdit}>
            Cancel
          </button>
        </div>
      )}
      <textarea
        aria-label="Message"
        ref={inputRef}
        value={value}
        readOnly={loading || readOnly}
        rows={1}
        autoComplete="off"
        spellCheck={false}
        aria-describedby="message-count"
        aria-invalid={over}
        placeholder="Ask Privacy Shield anything..."
        onKeyDown={keyDown}
        onChange={(e) => onChange(e.target.value)}
      />
      <div className="composer-actions">
        <button
          type="button"
          onClick={showPrivacy}
          aria-haspopup="dialog"
          className="composer-privacy"
        >
          <LockKeyhole size={15} />
          Privacy details
        </button>
        <span id="message-count" className={over ? 'over-limit' : ''}>
          {count.toLocaleString('en-US')} / {limit.toLocaleString('en-US')}
          {over && (
            <span className="sr-only" role="alert">
              Character limit exceeded
            </span>
          )}
        </span>
        <button
          type="button"
          className="send"
          aria-label={loading ? 'Stop response' : editing ? 'Submit edit' : 'Send message'}
          title={loading ? 'Stop waiting for response' : editing ? 'Submit edit' : 'Send message'}
          disabled={!loading && disabled}
          onClick={loading ? onStop : onSubmit}
        >
          {loading ? <Square size={18} /> : editing ? <Check size={22} /> : <ArrowUp size={22} />}
        </button>
      </div>
    </div>
  )
}
