import { lazy, Suspense, useId, useRef, useState } from 'react'
import HighlightedMessage from './HighlightedMessage'
import MessageComparison, { RedactedText } from './MessageComparison'
import PrivacyReport from './PrivacyReport'
import { Workflow } from 'lucide-react'
import MessageActions, { CopyButton } from '../chat/MessageActions'
import '../../styles/privacy.css'
const MarkdownRenderer = lazy(() => import('../chat/MarkdownRenderer'))
const tabs = [
  ['original', 'Original message'],
  ['redacted', 'Redacted message'],
  ['ai', 'AI response'],
  ['final', 'Final response'],
]
export default function MessageStageTabs({
  user,
  response,
  onEdit,
  onRetry,
  onRegenerate,
  onViewPipeline,
}) {
  const stages = response?.stages || {
    original: user.content,
    redacted: null,
    ai: null,
    final: response?.content ?? null,
    spans: null,
  }
  const [selected, setSelected] = useState(response ? 'final' : 'original')
  const [compare, setCompare] = useState(false)
  const id = useId(),
    refs = useRef([])
  const available = tabs.filter(([key]) => typeof stages[key] === 'string')
  const active = typeof stages[selected] === 'string' ? selected : 'original'
  function keyboard(e) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
    e.preventDefault()
    const index = available.findIndex(([key]) => key === active)
    const next =
      e.key === 'Home'
        ? 0
        : e.key === 'End'
          ? available.length - 1
          : (index + (e.key === 'ArrowRight' ? 1 : -1) + available.length) % available.length
    const key = available[next][0]
    setSelected(key)
    setCompare(false)
    refs.current[tabs.findIndex(([k]) => k === key)]?.focus()
  }
  return (
    <article className="privacy-stage" aria-label="Message privacy comparison">
      <div className="privacy-toolbar">
        <div role="tablist" aria-label="Message stages" onKeyDown={keyboard}>
          {tabs.map(([key, label], i) => (
            <button
              key={key}
              ref={(el) => {
                refs.current[i] = el
              }}
              type="button"
              role="tab"
              id={`${id}-${key}`}
              aria-controls={`${id}-panel`}
              aria-selected={active === key && !compare}
              tabIndex={active === key ? 0 : -1}
              disabled={typeof stages[key] !== 'string'}
              title={
                typeof stages[key] !== 'string'
                  ? 'Unavailable: no validated result was returned.'
                  : label
              }
              onClick={() => {
                setSelected(key)
                setCompare(false)
              }}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          disabled={stages.redacted === null}
          aria-pressed={compare}
          onClick={() => setCompare(!compare)}
        >
          Compare
        </button>
      </div>
      <div
        role={compare ? 'region' : 'tabpanel'}
        id={`${id}-panel`}
        aria-labelledby={compare ? undefined : `${id}-${active}`}
        aria-label={compare ? 'Original and redacted comparison' : undefined}
        tabIndex={0}
      >
        {compare ? (
          <MessageComparison stages={stages} />
        ) : (
          <>
            <CopyButton
              key={`${response?.id}-${active}`}
              text={stages[active]}
              label={tabs.find(([key]) => key === active)[1]}
            />
            {active === 'original' && (
              <HighlightedMessage text={stages.original} spans={stages.spans} />
            )}
            {active === 'redacted' && (
              <>
                <p>
                  {response?.metadata?.providerSubmissionAttempted
                    ? 'User-message portion submitted to the AI provider. System instructions are not shown.'
                    : 'Provider submission is unconfirmed.'}
                </p>
                <RedactedText text={stages.redacted} />
              </>
            )}
            {active === 'ai' && (
              <>
                <p>AI response before restoration</p>
                <RedactedText text={stages.ai} />
              </>
            )}
            {active === 'final' && (
              <Suspense fallback={<p>Formatting response…</p>}>
                <MarkdownRenderer content={stages.final} />
              </Suspense>
            )}
          </>
        )}
      </div>
      {!response && <p>Other stages are unavailable until processing completes successfully.</p>}
      {user.error && (
        <p role="alert">
          {response ? 'Latest attempt failed. The previous successful result is preserved. ' : ''}
          {user.error}
        </p>
      )}
      {user.status === 'cancelled' && (
        <p>Stopped waiting in the browser. Backend or AI processing may still continue.</p>
      )}
      <PrivacyReport metadata={response?.metadata} />
      <MessageActions
        message={user.status === 'completed' && response ? response : user}
        stageView
        onEdit={onEdit}
        onRetry={onRetry}
        onRegenerate={response && onRegenerate}
      >
        <button
          type="button"
          className="message-action"
          aria-label="View pipeline"
          title="View pipeline"
          disabled={!user.attempt}
          onClick={onViewPipeline}
        >
          <Workflow size={16} />
        </button>
      </MessageActions>
    </article>
  )
}
