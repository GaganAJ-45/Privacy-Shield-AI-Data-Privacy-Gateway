import HighlightedMessage from './HighlightedMessage'
export function RedactedText({ text }) {
  // These are presentation tokens only; detection highlights always use backend offsets.
  return (
    <div className="privacy-text">
      {text
        .split(/(\[[A-Z][A-Z0-9_]*_[1-9][0-9]*\])/g)
        .map((part, i) =>
          /^\[[A-Z][A-Z0-9_]*_[1-9][0-9]*\]$/.test(part) ? (
            <mark key={i}>{part}</mark>
          ) : (
            <span key={i}>{part}</span>
          ),
        )}
    </div>
  )
}
export default function MessageComparison({ stages }) {
  return (
    <div className="privacy-comparison">
      <section>
        <h4>Original message</h4>
        <HighlightedMessage text={stages.original} spans={stages.spans} />
      </section>
      <section>
        <h4>Redacted message</h4>
        <RedactedText text={stages.redacted} />
      </section>
    </div>
  )
}
